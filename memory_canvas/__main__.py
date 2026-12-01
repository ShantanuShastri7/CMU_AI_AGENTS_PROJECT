from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

from .config import endpoint, load_config, load_env, resolve_model
from .data import load_histories, longmemeval, mab, read_json, select, source_counts, write_histories
from .types import digest


def raw_rows(args):
    if args.input:
        path = Path(args.input)
        return read_json(path), {'input': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    if not args.revision:
        raise ValueError('--revision is required for Hugging Face downloads; use a commit SHA or main (resolved and recorded)')
    try:
        from huggingface_hub import HfApi, hf_hub_download
    except ImportError:
        raise ValueError('Install the data extra: uv sync --extra data') from None
    repo = 'xiaowu0162/longmemeval-cleaned' if args.benchmark == 'lme' else 'ai-hyz/MemoryAgentBench'
    revision = HfApi().dataset_info(repo, revision=args.revision).sha
    provenance = {'repo': repo, 'revision': revision, 'split': args.split}
    if args.benchmark == 'lme':
        path = hf_hub_download(repo, 'longmemeval_s_cleaned.json', repo_type='dataset', revision=revision)
        return read_json(path), provenance
    if not args.split:
        raise ValueError('MAB needs --split Conflict_Resolution or Accurate_Retrieval')
    from datasets import load_dataset
    return list(load_dataset(repo, split=args.split, revision=revision)), provenance


def main(argv=None):
    parser = argparse.ArgumentParser(description='Versioned Fact Canvas research harness (no training required)')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('prepare', 'sources'):
        p = commands.add_parser(name)
        p.add_argument('--benchmark', choices=['lme', 'mab'], required=True)
        p.add_argument('--input', help='Native local JSON/JSONL; otherwise fetch Hugging Face')
        p.add_argument('--split')
        p.add_argument('--revision')
        if name == 'prepare':
            p.add_argument('--source-regex', default='fact(?:consolidation)?_(sh|mh)')
            p.add_argument('--context-regex', help='Additional metadata.source filter (e.g. 64k)')
            p.add_argument('--chunk-chars', type=int, default=4000)
            p.add_argument('--output', required=True)
    p = commands.add_parser('sample')
    p.add_argument('--data', required=True)
    p.add_argument('--count', type=int, required=True)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--exclude', help='Earlier selection manifest; excludes ALL its histories for disjoint development/test')
    p.add_argument('--output', required=True)
    for name in ('run', 'preview', 'doctor', 'probe', 'judge'):
        p = commands.add_parser(name)
        p.add_argument('--config', default='configs/base.toml')
        p.add_argument('--env-file', help='Explicit dotenv path; exported variables take precedence')
        if name not in {'doctor', 'probe'}:
            p.add_argument('--data', required=True)
        if name in {'doctor', 'probe'}:
            p.add_argument('--role', choices=['reader', 'extractor', 'planner', 'judge'],
                           default='reader' if name == 'probe' else None)
        if name == 'probe':
            p.add_argument('--cache', default='.cache/provider-probes.sqlite')
        if name in {'run', 'preview'}:
            p.add_argument('--selection')
            p.add_argument('--limit', type=int)
            p.add_argument('--seed', type=int, default=42)
        if name in {'run', 'judge'}:
            p.add_argument('--run-dir', required=True)
            p.add_argument('--cache', default='.cache/canvas.sqlite')
        if name == 'run':
            p.add_argument('--retry-errors', action='store_true')
        if name == 'judge':
            p.add_argument('--upstream-evaluator', required=True, help='Trusted LongMemEval/src/evaluation/evaluate_qa.py')
            p.add_argument('--output', required=True)
    p = commands.add_parser('summarize')
    p.add_argument('--run-dir', required=True)
    p.add_argument('--judge-file')
    p.add_argument('--output')
    p = commands.add_parser('export-lme')
    p.add_argument('--run-dir', required=True)
    p.add_argument('--condition', required=True)
    p.add_argument('--replicate', type=int, default=0)
    p.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    if getattr(args, 'env_file', None):
        load_env(args.env_file)
    if args.command in {'prepare', 'sources'}:
        rows, provenance = raw_rows(args)
        if args.command == 'sources':
            print(json.dumps({'provenance': provenance, 'sources': source_counts(rows)}, indent=2))
        else:
            histories = longmemeval(rows) if args.benchmark == 'lme' else mab(rows, args.source_regex, args.context_regex, args.chunk_chars)
            write_histories(histories, args.output, {**provenance, 'adapter': args.benchmark,
                'source_regex': args.source_regex, 'context_regex': args.context_regex, 'chunk_chars': args.chunk_chars})
            # Validate saved IDs and timestamps before declaring preparation successful.
            load_histories(args.output)
            print(f'Prepared {len(histories)} histories, {sum(len(h.questions) for h in histories)} questions: {args.output}')
    elif args.command == 'sample':
        histories = load_histories(args.data)
        eligible = histories
        if args.exclude:
            old = json.loads(Path(args.exclude).read_text())
            if old['dataset_sha256'] != digest([h.to_dict() for h in histories]):
                raise ValueError('Excluded selection belongs to a different dataset')
            eligible = [h for h in histories if h.id not in set(old['history_ids'])]
        chosen = select(eligible, limit=args.count, seed=args.seed)
        n = sum(len(h.questions) for h in chosen)
        if n < args.count:
            raise ValueError(f'Only {n} eligible questions remain; reduce --count or use a different development dataset')
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({'dataset_sha256': digest([h.to_dict() for h in histories]),
            'seed': args.seed, 'history_ids': [h.id for h in chosen],
            'question_ids': [q.id for h in chosen for q in h.questions]}, indent=2))
        print(f'Saved {n} question IDs from {len(chosen)} histories: {output}')
    elif args.command == 'doctor':
        config = load_config(args.config)
        roles = ['reader']
        if config.get('experiment', {}).get('extraction', 'llm') == 'llm':
            roles.append('extractor')
        if config.get('experiment', {}).get('planner', 'rules') == 'llm':
            roles.append('planner')
        if args.role:
            roles = [args.role]
        for role in roles:
            url, model, _ = endpoint(resolve_model(config, role))
            print(json.dumps({'role': role, 'endpoint': url, 'model': model, 'configured': True}))
        print('Configuration only: no network request, balance check, GPU start or billable inference performed.')
    elif args.command == 'probe':
        # Explicitly paid, tiny format/endpoint check; unrelated to benchmark scores.
        from dataclasses import asdict
        from .api import Cache, Client, content
        from .tokens import TokenCounter
        config = load_config(args.config)
        settings = {**resolve_model(config, args.role), 'retries': 0}
        prompt, expected = ('Reply with exactly READY.', 'ready')
        if args.role == 'judge':
            prompt, expected = ('Question: What is 2 + 2? Reference answer: 4. Candidate answer: 4. '
                                'Is the candidate correct? Reply with exactly yes or no.', 'yes')
        client = Client(Cache(args.cache), TokenCounter(), {'max_api_attempts': 1, 'max_reserved_tokens': 100000})
        try:
            response = client.complete(settings, [{'role': 'user', 'content': prompt}], role=args.role)
            text = content(response).strip()
            ok = text.lower().rstrip('.') == expected and response.finish_reason in {'stop', 'end_turn'}
            if not ok and response.cache_key:
                client.cache.delete(response.cache_key)
            _, model, _ = endpoint(settings)
            print(json.dumps({'role': args.role, 'model': model, 'status': 'ok' if ok else 'unexpected_response',
                'finish_reason': response.finish_reason, 'response': text[:300],
                'usage': asdict(response.usage), 'cache_hit': response.cache_hit,
                'note': 'Provider format check only; not benchmark evidence.'}, indent=2))
            return 0 if ok else 2
        finally:
            client.cache.db.close()
    elif args.command == 'preview':
        from .data import chunks
        config = load_config(args.config)
        histories = load_histories(args.data)
        selection = json.loads(Path(args.selection).read_text()) if args.selection else None
        if selection and selection['dataset_sha256'] != digest([h.to_dict() for h in histories]):
            raise ValueError('Selection does not match dataset')
        histories = select(histories, set(selection['question_ids']) if selection else None, args.limit, args.seed)
        exp = config.get('experiment', {})
        n = sum(len(h.questions) for h in histories)
        conditions = exp.get('conditions', ['C0', 'C1', 'C2', 'C3'])
        extraction_calls = sum(len(chunks(s.text, exp.get('extraction_chunk_chars', 6000))) for h in histories for s in h.sessions)
        if exp.get('extraction', 'llm') != 'llm' or not any(c.startswith('C') for c in conditions):
            extraction_calls = 0
        reader_calls = n * len(conditions) * exp.get('replicates', 1)
        print(json.dumps({'histories': len(histories), 'questions': n, 'conditions': conditions,
            'uncached_extraction_calls': extraction_calls,
            'uncached_planner_calls': n if exp.get('planner') == 'llm' else 0,
            'answer_generations': reader_calls,
            'reader_call_ceiling_without_retries': reader_calls * (exp.get('max_tool_calls', 2) + 1 if exp.get('integration') == 'tool' else 1),
            'note': 'No model calls. Excludes judge calls/retries. Extraction can dominate on LongMemEval; start small.'}, indent=2))
    elif args.command == 'run':
        from .runner import run
        result = run(load_config(args.config), args.data, args.run_dir, args.cache, args.selection, args.limit, args.seed,
                     retry_errors=args.retry_errors)
        print(json.dumps({k: v for k, v in result.items() if k != 'groups'}, indent=2))
        return 0 if result['all_planned_successful'] else 2
    elif args.command == 'judge':
        from .judge import judge
        result = judge(load_config(args.config), args.data, args.run_dir, args.upstream_evaluator, args.output, args.cache)
        print(json.dumps(result, indent=2))
        return 0 if result['all_planned_judged'] else 2
    elif args.command == 'summarize':
        from .metrics import paired_bootstrap, summarize
        result = summarize(args.run_dir, args.judge_file)
        result['paired_contrasts'] = [paired_bootstrap(args.run_dir, 'C2', c, judge_file=args.judge_file) for c in ('C0', 'C1', 'C3')]
        output = json.dumps(result, indent=2)
        if args.output:
            Path(args.output).write_text(output)
            import csv
            groups = result['groups']
            if groups:
                with Path(args.output).with_suffix('.csv').open('w', newline='') as handle:
                    fields = [k for k in groups[0] if k not in {'by_history_accuracy', 'by_context_accuracy'}]
                    writer = csv.DictWriter(handle, fieldnames=fields, extrasaction='ignore')
                    writer.writeheader()
                    writer.writerows(groups)
        print(output)
    elif args.command == 'export-lme':
        from .metrics import latest_results
        rows = [r for r in latest_results(Path(args.run_dir) / 'results.jsonl') if r['status'] == 'ok'
                and r['condition'] == args.condition and r.get('replicate', 0) == args.replicate
                and r['metric'] == 'longmemeval_judge_required']
        if not rows:
            raise ValueError('No matching successful native LongMemEval predictions')
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(''.join(json.dumps({'question_id': r['question_id'], 'hypothesis': r['prediction']}) + '\n' for r in rows))
        print(f'Exported {len(rows)} predictions: {path}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, FileNotFoundError, KeyError) as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        sys.exit(2)
