"""Read-only progress display for an existing experiment. Makes no API calls.

Example: .venv/bin/python scripts/monitor_run.py runs/research-sail-v2/dev-facts
Use another terminal; Ctrl-C stops this monitor, not the experiment.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from memory_canvas.config import resolve_model
from memory_canvas.data import chunks, load_histories, select
from memory_canvas.extract import EXTRACT_PROMPT
from memory_canvas.types import digest


def records(path):
    """An active writer can leave an unfinished last line during a read."""
    if not path.exists():
        return []
    result = []
    with path.open(encoding='utf-8') as handle:
        for line in handle:
            try:
                result.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return result


def extraction_keys(manifest, dataset):
    """Reconstruct compatible extraction checkpoint IDs without reading credentials.

    Endpoint/model identities come from the saved manifest, not a private env
    file. This intentionally does not import or change the running client.
    """
    config = manifest['config']
    exp = config.get('experiment', {})
    conditions = exp.get('conditions', [])
    if exp.get('extraction', 'llm') != 'llm' or not any(c.startswith('C') for c in conditions):
        return []
    model = manifest['models']['extractor']
    if model.get('kind') == 'mock':
        return []
    histories = select(load_histories(dataset), ids=set(manifest['selected_question_ids']))
    if digest([h.to_dict() for h in histories]) != manifest['dataset_sha256']:
        raise ValueError('Monitoring dataset differs from the run manifest')
    url = model['endpoint'].rstrip('/')
    if url.endswith('/chat/completions'):
        url = url[:-len('/chat/completions')]
    depth = int(exp.get('extraction_split_depth', 3))
    minimum = int(exp.get('extraction_min_chunk_chars', 300))
    identity = {'endpoint': url, 'model': model['model'], 'settings': resolve_model(config, 'extractor'),
                'prompt': EXTRACT_PROMPT, 'repairs': int(exp.get('extraction_repairs', 2)),
                'max_depth': depth, 'minimum': minimum}
    # This schema matches the extraction cache protocol, not the API request cache.
    keys = []
    for h in histories:
        for s in h.sessions:
            for part in chunks(s.text, int(exp.get('extraction_chunk_chars', 6000))):
                fields = {'identity': identity, 'source_id': s.id, 'observed_at': s.observed_at,
                          'source': part, 'remaining_depth': depth}
                candidates = [digest({'kind': 'validated-extraction-v2', **fields})]
                policy = exp.get('extraction_failure_policy', 'error')
                if policy != 'error':
                    candidates.append(digest({'kind': 'validated-extraction-v3', 'failure_policy': policy, **fields}))
                keys.append(tuple(candidates))
    return list(dict.fromkeys(keys))


def snapshot(run_dir, manifest, expected_keys, cache_path):
    latest = {(r.get('question_id'), r.get('condition'), r.get('replicate', 0)): r
              for r in records(run_dir/'results.jsonl')}
    total = manifest['planned_records']
    ok = sum(r.get('status') == 'ok' for r in latest.values())
    errors = sum(r.get('status') == 'error' for r in latest.values())
    lines = [f'Run: {run_dir}    {datetime.now().strftime("%H:%M:%S")}',
             f'Answers: {ok}/{total} successful; {errors} errors; {max(0, total-len(latest))} not recorded yet']
    counts = Counter((r.get('condition'), r.get('status')) for r in latest.values())
    for condition, planned in manifest.get('planned_by_condition', {}).items():
        lines.append(f'  {condition:10} {counts[condition,"ok"]:3}/{planned} successful  {counts[condition,"error"]} errors')
    if expected_keys:
        if cache_path.exists():
            try:
                db = sqlite3.connect(cache_path.resolve().as_uri()+'?mode=ro', uri=True, timeout=.5)
                try:
                    keys = {row[0] for row in db.execute('SELECT key FROM cache')}
                finally:
                    db.close()
                done = sum(any(key in keys for key in candidates) for candidates in expected_keys)
                lines.append(f'Extraction checkpoints: {done}/{len(expected_keys)} unique original chunks completed/cached')
                lines.append('  Completed chunks may include explicitly unresolved source excerpts; inspect extraction-quality audits.')
                lines.append('  Split children and repair attempts can be in progress before a parent chunk completes.')
            except sqlite3.Error:
                lines.append('Extraction checkpoints: cache busy; checking again on the next refresh.')
        else:
            lines.append('Extraction checkpoints: waiting for the request cache.')
    if not latest:
        lines.append('No answers recorded yet; ingestion or the first answer request may still be in progress.')
    progress = records(run_dir/'extraction-progress.jsonl')
    if progress:
        event = progress[-1]
        age = max(0, time.time() - datetime.fromisoformat(event['time_utc']).timestamp())
        lines.append(f"Last extraction event ({age:.0f}s ago): {event.get('status')} "
                     f"source={event.get('source_id')} chunk={event.get('chunk')} "
                     f"attempt={event.get('repair_attempt', '-')}")
        if event.get('error'):
            lines.append(f"  {event['error'][:250]}")
    if cache_path.exists():
        age = max(0, time.time()-cache_path.stat().st_mtime)
        lines.append(f'Shared cache last updated {age:.0f}s ago (activity may include other runs).')
    for row in [r for r in latest.values() if r.get('status') == 'error'][-2:]:
        lines.append(f'Error [{row.get("condition")}]: {row.get("error", "unknown")[:250]}')
    if ok == total:
        lines.append('All planned answers completed. LongMemEval still needs judging if not already scored.')
    lines.append('Read-only monitor. Ctrl-C here stops monitoring only. Check Sail dashboard for live spend/request activity.')
    return '\n'.join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run_dir', type=Path)
    p.add_argument('--data', type=Path, help='Canonical dataset JSONL; inferred for the research helper run names')
    p.add_argument('--cache', type=Path, default=Path('.cache/canvas.sqlite'))
    p.add_argument('--interval', type=float, default=5)
    p.add_argument('--once', action='store_true')
    args = p.parse_args(argv)
    if args.interval < 1:
        p.error('--interval must be at least one second')
    path = args.run_dir/'manifest.json'
    if not path.exists():
        p.error(f'Run manifest does not exist: {path}')
    manifest = json.loads(path.read_text())
    dataset = args.data
    if dataset is None:
        if 'facts' in args.run_dir.name or args.run_dir.name == 'smoke':
            dataset = Path('data/prepared/fact6k.jsonl')
        elif 'lme' in args.run_dir.name:
            dataset = Path('data/prepared/lme-s.jsonl')
    expected = extraction_keys(manifest, dataset) if dataset and dataset.exists() else []
    try:
        while True:
            if sys.stdout.isatty() and not args.once:
                print('\033[2J\033[H', end='')
            print(snapshot(args.run_dir, manifest, expected, args.cache), flush=True)
            if args.once:
                return 0
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print('\nMonitor stopped; experiment was not interrupted.')
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
