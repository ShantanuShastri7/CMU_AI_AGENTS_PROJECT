from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from .api import Cache, Client
from .config import endpoint, resolve_model
from .data import context_accounting, load_histories, select
from .extract import extract, plan
from .memory import CONDITIONS, FactCanvas
from .normalization import NORMALIZATION_VERSION, normalization_audit
from .metrics import latest_results, lexical, normalize, summarize
from .reader import answer
from .tokens import TokenCounter
from .types import BudgetExceeded, Usage, digest


def difference(after: Usage, before: Usage) -> Usage:
    return Usage(**{k: getattr(after, k) - getattr(before, k) for k in asdict(after)})


def append(path: Path, row: dict):
    with path.open('a') as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + '\n')
        handle.flush()


def code_fingerprint():
    return digest({p.name: p.read_text() for p in sorted(Path(__file__).parent.glob('*.py'))})


def model_identities(config):
    result = {}
    for role in ('reader', 'extractor', 'planner', 'judge'):
        # Unused roles may legitimately have no credentials configured.
        settings = resolve_model(config, role)
        import os
        result[role] = {'kind': settings.get('kind', 'openai'),
                        'model': os.environ.get(settings.get('model_env', ''), settings.get('model', '')),
                        'endpoint': os.environ.get(settings.get('base_url_env', ''), settings.get('base_url', 'mock://offline' if settings.get('kind') == 'mock' else '')),
                        'cache_namespace': settings.get('cache_namespace', '')}
    # Validate URLs before writing them; never persist credentials in a URL.
    from urllib.parse import urlsplit
    for item in result.values():
        url = urlsplit(item['endpoint'])
        if url.username or url.password or url.query or url.fragment:
            raise ValueError('Credential/query-bearing endpoint URL is not allowed')
    return result


def run(config: dict, dataset_path, run_dir, cache_path='.cache/canvas.sqlite',
        selection_path=None, limit=None, seed=42, client=None, retry_errors=False):
    histories = load_histories(dataset_path)
    selection = json.loads(Path(selection_path).read_text()) if selection_path else None
    if selection and selection.get('dataset_sha256') != digest([h.to_dict() for h in histories]):
        raise ValueError('Selection manifest belongs to a different dataset')
    histories = select(histories, ids=set(selection['question_ids']) if selection else None, limit=limit, seed=seed)
    if not histories:
        raise ValueError('No selected histories')
    exp = config.get('experiment', {})
    conditions = exp.get('conditions', ['C0', 'C1', 'C2', 'C3'])
    if not conditions or len(set(conditions)) != len(conditions) or set(conditions) - CONDITIONS:
        raise ValueError('Invalid/duplicate conditions')
    replicates = int(exp.get('replicates', 1))
    if replicates < 1:
        raise ValueError('replicates must be positive')
    counter = TokenCounter(exp.get('tokenizer'), exp.get('tokenizer_local_only', True))
    owns_client = client is None
    accounting = context_accounting(histories)
    identity = {'config': config, 'models': model_identities(config),
                'dataset_sha256': digest([h.to_dict() for h in histories]), 'code_sha256': code_fingerprint(),
                'token_counter': counter.label, 'key_normalization': NORMALIZATION_VERSION,
                'context_accounting': accounting}
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = run_dir / 'manifest.json'
    expected = sum(len(h.questions) for h in histories) * len(conditions) * replicates
    signature = digest(identity)
    if manifest_path.exists():
        if json.loads(manifest_path.read_text())['signature'] != signature:
            raise ValueError('Run directory has different data/config/code/model identity. Use a new run directory.')
    else:
        manifest_path.write_text(json.dumps({**identity, 'signature': signature, 'planned_records': expected,
            'planned_by_condition': {c: sum(len(h.questions) for h in histories) * replicates for c in conditions},
            'selected_question_ids': [q.id for h in histories for q in h.questions],
            'created_utc': datetime.now(timezone.utc).isoformat(),
            'note': 'Raw provider usage is logical per method; physical shared expenditure is in invocations.jsonl. No dollar estimate.'}, indent=2))
    results_path = run_dir / 'results.jsonl'
    client = client or Client(Cache(cache_path), counter, config.get('budget'))
    previous = latest_results(results_path)
    done = {(r['question_id'], r['condition'], r.get('replicate', 0)) for r in previous
            if r['status'] == 'ok' or not retry_errors}
    (run_dir / 'stores').mkdir(exist_ok=True)
    started = time.monotonic()
    state = 'complete'
    try:
        for history in histories:
            context_id = accounting['history_context_ids'][history.id]
            ingestion_id = accounting['history_ingestion_ids'][history.id]
            ingestion_questions = accounting['ingestion_groups'][ingestion_id]['questions']
            pending = [(q, c, rep) for q in history.questions for rep in range(replicates) for c in conditions
                       if (q.id, c, rep) not in done]
            if not pending:
                continue
            facts, ingest_usage, extraction_quality = [], Usage(), None
            needs_facts = any(c.startswith('C') for _, c, _ in pending)
            ingest_error = None
            if needs_facts:
                try:
                    def extraction_progress(event):
                        append(run_dir / 'extraction-progress.jsonl',
                               {'time_utc': datetime.now(timezone.utc).isoformat(), **event})
                        detail = f" reason={event['error']}" if event.get('error') else ''
                        print(f"[extract] {event['history_id']} source={event['source_id']} "
                              f"chunk={event['chunk']} {event['status']} "
                              f"chars={event['chars']} attempt={event.get('repair_attempt', '-')}{detail}", flush=True)

                    facts, ingest_usage = extract(history, config, client, progress=extraction_progress)
                    extraction_quality = {key: client.extraction_reports[-1][key] for key in
                        ('extracted_fact_records', 'source_excerpt_records', 'source_characters',
                         'source_excerpt_characters', 'source_excerpt_fraction_characters')}
                    (run_dir / 'stores' / f'{digest(history.id)[:24]}.json').write_text(json.dumps(
                        {'history_id': history.id, 'facts': [asdict(f) for f in facts],
                         'context_id': context_id, 'ingestion_group_id': ingestion_id,
                         'amortization_questions': ingestion_questions, 'key_normalization': normalization_audit(facts),
                         'extraction_quality': extraction_quality,
                         'logical_ingest_usage': asdict(ingest_usage)}, indent=2, ensure_ascii=False))
                except BudgetExceeded:
                    raise
                except Exception as exc:
                    ingest_error = type(exc).__name__ + ': ' + str(exc)
                finally:
                    if client.extraction_reports and client.extraction_reports[-1]['history_id'] == history.id:
                        (run_dir / 'stores' / f'{digest(history.id)[:24]}.audit.json').write_text(
                            json.dumps(client.extraction_reports[-1], indent=2, ensure_ascii=False))
            store = FactCanvas(history, facts, counter, int(exp.get('memory_tokens', 2048)),
                               int(exp.get('top_k', 8)), int(exp.get('raw_chunk_chars', 4000)))
            plans = {}
            for question, condition, rep in pending:
                key = (question.id, condition, rep)
                row = {'question_id': question.id, 'history_id': history.id, 'benchmark': history.benchmark,
                       'context_id': context_id, 'ingestion_group_id': ingestion_id,
                       'ingestion_amortization_questions': ingestion_questions,
                       'extraction_quality': extraction_quality if condition.startswith('C') else None,
                       'category': question.category, 'condition': condition, 'replicate': rep, 'metric': question.metric}
                before, begin_hits = client.logical_usage, client.cache_hits
                qstarted = time.monotonic()
                try:
                    if condition.startswith('C') and ingest_error:
                        raise ValueError('History extraction failed: ' + ingest_error)
                    if question.id not in plans:
                        plans[question.id] = plan(question, config, client)
                    query_plan, planner_usage = plans[question.id]
                    reader_before = client.logical_usage
                    prediction, _, views, tool_calls, finish = answer(question, query_plan, store, condition, config, client, rep)
                    reader_usage = difference(client.logical_usage, reader_before)
                    scores = lexical(prediction, question.answers)
                    upkeep = ingest_usage.scaled(1 / ingestion_questions) if condition.startswith('C') else Usage().scaled(1)
                    total = {k: reader_usage.scaled(1)[k] + planner_usage.scaled(1)[k] + upkeep[k] for k in upkeep}
                    row.update(status='ok', prediction=prediction, finish_reason=finish,
                        truncated=finish in {'length', 'max_tokens'}, lexical=scores,
                        score=None if question.metric == 'longmemeval_judge_required' else scores['substring_exact_match'],
                        plan=asdict(query_plan), reader_usage=asdict(reader_usage), planner_usage=asdict(planner_usage),
                        amortized_ingest_usage=upkeep, amortized_system_usage=total,
                        memory=[v.audit() for v in views], tool_calls=tool_calls,
                        stale_mention_proxy=any(normalize(x) in normalize(prediction) for x in question.stale_answers) if question.stale_answers else None,
                        stale_proxy_note='Mention match requires manual assertion/current-vs-history audit; not stale-answer rate')
                    if exp.get('save_context', False):
                        row['retrieved_contexts'] = [v.text for v in views]
                except BudgetExceeded:
                    raise
                except Exception as exc:
                    row.update(status='error', error=type(exc).__name__ + ': ' + str(exc), score=None,
                               completed_request_usage_before_error=asdict(difference(client.logical_usage, before)))
                row.update(latency_seconds=time.monotonic() - qstarted, cache_hits_in_execution=client.cache_hits - begin_hits)
                append(results_path, row)
                done.add(key)
                print(f"{len(done)}/{expected} {condition} {question.id} {row['status']}", flush=True)
    except BudgetExceeded as exc:
        state = 'budget_exhausted'
        print(str(exc), flush=True)
    finally:
        append(run_dir / 'invocations.jsonl', {'time_utc': datetime.now(timezone.utc).isoformat(), 'state': state,
            'seconds': time.monotonic() - started, 'physical_api_attempts': client.attempts,
            'physical_success_usage': asdict(client.physical_usage), 'estimated_reserved_tokens': client.reserved_tokens,
            'cache_hits': client.cache_hits, 'note': 'Failed requests may be billed; usage not returned by provider is unknown.'})
        if owns_client:
            client.cache.db.close()
    summary = summarize(run_dir)
    (run_dir / 'summary.json').write_text(json.dumps(summary, indent=2))
    return summary
