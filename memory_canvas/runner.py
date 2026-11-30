from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from .api import Cache, ChatHTTPError, Client
from .config import endpoint, resolve_model
from .data import load_histories, select
from .extract import extract, plan
from .memory import CONDITIONS, RETENTION_CONDITIONS, FactCanvas, validate_store_budget
from .metrics import latest_results, lexical, normalize, summarize
from .reader import ACTION_METRIC, answer
from .variants import ACTION_VARIANTS, parse_reply
from .tokens import TokenCounter
from .types import BudgetExceeded, Usage, canonical, digest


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
    abort_http_status = {400, 401, 403, 404, 422} if exp.get('fail_fast_provider', False) else set()
    conditions = exp.get('conditions', ['C0', 'C1', 'C2', 'C3'])
    if not conditions or len(set(conditions)) != len(conditions) or set(conditions) - CONDITIONS:
        raise ValueError('Invalid/duplicate conditions')
    storage_bytes = exp.get('storage_bytes')
    validate_store_budget(storage_bytes)
    if storage_bytes is None and RETENTION_CONDITIONS.intersection(conditions):
        raise ValueError('Retention conditions require [experiment].storage_bytes')
    if (exp.get('reader_variant', 'baseline') not in ACTION_VARIANTS
            and any(q.metric == ACTION_METRIC for h in histories for q in h.questions)):
        raise ValueError('This reader_variant is defined for text probes only; action probes take '
                         + ', '.join(ACTION_VARIANTS))
    replicates = int(exp.get('replicates', 1))
    if replicates < 1:
        raise ValueError('replicates must be positive')
    counter = TokenCounter(exp.get('tokenizer'), exp.get('tokenizer_local_only', True))
    client = client or Client(Cache(cache_path), counter, config.get('budget'))
    identity = {'config': config, 'models': model_identities(config),
                'dataset_sha256': digest([h.to_dict() for h in histories]), 'code_sha256': code_fingerprint(),
                'token_counter': counter.label}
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
    previous = latest_results(results_path)
    done = {(r['question_id'], r['condition'], r.get('replicate', 0)) for r in previous
            if r['status'] == 'ok' or not retry_errors}
    (run_dir / 'stores').mkdir(exist_ok=True)
    started = time.monotonic()
    state = 'complete'
    try:
        for history in histories:
            pending = [(q, c, rep) for q in history.questions for rep in range(replicates) for c in conditions
                       if (q.id, c, rep) not in done]
            if not pending:
                continue
            facts, ingest_usage = [], Usage()
            needs_facts = any(c.startswith('C') for _, c, _ in pending)
            ingest_error = None
            if needs_facts:
                try:
                    facts, ingest_usage = extract(history, config, client)
                    (run_dir / 'stores' / f'{digest(history.id)[:24]}.json').write_text(json.dumps(
                        {'history_id': history.id, 'facts': [asdict(f) for f in facts],
                         'logical_ingest_usage': asdict(ingest_usage)}, indent=2, ensure_ascii=False))
                except BudgetExceeded:
                    raise
                except ChatHTTPError as exc:
                    if exc.status in abort_http_status:
                        raise
                    ingest_error = type(exc).__name__ + ': ' + str(exc)
                except Exception as exc:
                    ingest_error = type(exc).__name__ + ': ' + str(exc)
            store = FactCanvas(history, facts, counter, int(exp.get('memory_tokens', 2048)),
                               int(exp.get('top_k', 8)), int(exp.get('raw_chunk_chars', 4000)),
                               storage_bytes=storage_bytes, retrieval=exp.get('retrieval', 'standard'))
            plans = {}
            for question, condition, rep in pending:
                key = (question.id, condition, rep)
                row = {'question_id': question.id, 'history_id': history.id, 'benchmark': history.benchmark,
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
                    reply, _, views, tool_calls, finish = answer(question, query_plan, store, condition, config, client, rep)
                    # doubt/confirm: score the text after the reply tag; other variants score the reply as is.
                    # Action probes are tool calls, so reply tags never apply to them.
                    action, prediction, format_miss = parse_reply(
                        reply, 'baseline' if question.metric == ACTION_METRIC
                        else exp.get('reader_variant', 'baseline'))
                    reader_usage = difference(client.logical_usage, reader_before)
                    if exp.get('require_complete_reader', False) and finish in {'length', 'max_tokens'}:
                        raise ValueError('Reader reached its output limit before completing the response')
                    scores = lexical(prediction, question.answers)
                    score = scores['substring_exact_match']
                    if question.metric == ACTION_METRIC:
                        score = float(any(canonical(prediction) == canonical(expected)
                                          for expected in question.answers))
                    elif question.metric == 'exact_match':
                        score = scores['exact_match']
                    upkeep = ingest_usage.scaled(1 / len(history.questions)) if condition.startswith('C') else Usage().scaled(1)
                    total = {k: reader_usage.scaled(1)[k] + planner_usage.scaled(1)[k] + upkeep[k] for k in upkeep}
                    row.update(status='ok', prediction=prediction, raw_prediction=reply,
                        reader_variant=exp.get('reader_variant', 'baseline'), action=action, format_miss=format_miss,
                        finish_reason=finish,
                        truncated=finish in {'length', 'max_tokens'}, lexical=scores,
                        score=None if question.metric == 'longmemeval_judge_required' else score,
                        plan=asdict(query_plan), reader_usage=asdict(reader_usage), planner_usage=asdict(planner_usage),
                        amortized_ingest_usage=upkeep, amortized_system_usage=total,
                        memory=[v.audit() for v in views], tool_calls=tool_calls,
                        stale_mention_proxy=any(normalize(x) in normalize(prediction) for x in question.stale_answers) if question.stale_answers else None,
                        stale_proxy_note='Mention match requires manual assertion/current-vs-history audit; not stale-answer rate')
                    if question.metric == ACTION_METRIC:
                        row['stale_action'] = (any(canonical(prediction) == canonical(stale)
                                                   for stale in question.stale_answers)
                                               if question.stale_answers else None)
                    if exp.get('save_context', False):
                        row['retrieved_contexts'] = [v.text for v in views]
                except BudgetExceeded:
                    raise
                except Exception as exc:
                    if isinstance(exc, ChatHTTPError) and exc.status in abort_http_status:
                        raise
                    row.update(status='error', error=type(exc).__name__ + ': ' + str(exc), score=None,
                               completed_request_usage_before_error=asdict(difference(client.logical_usage, before)))
                row.update(latency_seconds=time.monotonic() - qstarted, cache_hits_in_execution=client.cache_hits - begin_hits)
                append(results_path, row)
                done.add(key)
                print(f"{len(done)}/{expected} {condition} {question.id} {row['status']}", flush=True)
    except BudgetExceeded as exc:
        state = 'budget_exhausted'
        print(str(exc), flush=True)
    except ChatHTTPError as exc:
        state = 'provider_rejected'
        print(f'Stopping stage on {exc}', flush=True)
    finally:
        append(run_dir / 'invocations.jsonl', {'time_utc': datetime.now(timezone.utc).isoformat(), 'state': state,
            'seconds': time.monotonic() - started, 'physical_api_attempts': client.attempts,
            'physical_success_usage': asdict(client.physical_usage), 'estimated_reserved_tokens': client.reserved_tokens,
            'cache_hits': client.cache_hits, 'note': 'Failed requests may be billed; usage not returned by provider is unknown.'})
    summary = summarize(run_dir)
    (run_dir / 'summary.json').write_text(json.dumps(summary, indent=2))
    return summary
