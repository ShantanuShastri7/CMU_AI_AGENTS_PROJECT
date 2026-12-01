"""Resume an existing generation phase for an explicitly bounded number of invocations.

Example: .venv/bin/python scripts/continue_research.py test-lme \
    --run-root runs/research-sail-v7 --max-invocations 4

Only an exit-code-2 budget stop with a newly written invocation log and no
answer errors is retried. No model/profile settings are changed. API requests
are made by research.sh; this wrapper reads local progress between invocations.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def records(path):
    if not path.exists():
        return []
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def coverage(run_dir):
    rows = {(r['question_id'], r['condition'], r.get('replicate', 0)): r
            for r in records(run_dir/'results.jsonl')}
    return sum(r['status'] == 'ok' for r in rows.values()), sum(r['status'] == 'error' for r in rows.values())


def main(argv=None, runner=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['test-lme', 'dev-lme', 'test-facts'])
    parser.add_argument('--run-root', required=True, type=Path)
    parser.add_argument('--max-invocations', required=True, type=int,
                        help='Maximum fresh invocations, including the first; no unbounded loop')
    args = parser.parse_args(argv)
    if args.max_invocations < 1:
        parser.error('--max-invocations must be positive')
    run_root = args.run_root if args.run_root.is_absolute() else ROOT/args.run_root
    run_root = run_root.resolve()
    run_dir = run_root/args.phase
    path = run_dir/'manifest.json'
    if not path.is_file():
        parser.error(f'Existing run manifest required: {path}. Start this phase once with research.sh first.')
    manifest = json.loads(path.read_text())
    budget = manifest.get('config', {}).get('budget', {})
    attempts, tokens = int(budget.get('max_api_attempts', 0)), int(budget.get('max_reserved_tokens', 0))
    if attempts < 1 or tokens < 1:
        parser.error('The existing run must define finite positive API-attempt and token-reservation limits.')
    planned = int(manifest['planned_records'])
    runner = runner or subprocess.run
    env = dict(os.environ, CANVAS_RUN_ROOT=str(run_root))
    command = ['bash', str(ROOT/'scripts/research.sh'), args.phase]
    # This prevents duplicate wrappers. A manually started research.sh process
    # does not take this lock; finish or interrupt it before using the wrapper.
    with (run_dir/'continue.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print('Another continuation wrapper holds this run lock; nothing started.', flush=True)
            return 1
        print(f'Run: {run_dir}', flush=True)
        print(f'At most {args.max_invocations} new invocations: '
              f'{attempts*args.max_invocations:,} physical API attempts and '
              f'{tokens*args.max_invocations:,} estimated reserved tokens total. '
              'Reservations are not dollar billing estimates.', flush=True)
        try:
            for index in range(args.max_invocations):
                ok, errors = coverage(run_dir)
                if errors:
                    print(f'Stopped: {errors} existing answer errors need inspection before automatic resumption.', flush=True)
                    return 1
                if ok == planned:
                    print(f'Generation complete: {ok}/{planned}. No further invocation needed.', flush=True)
                    return 0
                before = len(records(run_dir/'invocations.jsonl'))
                print(f'Invocation {index+1}/{args.max_invocations}; {ok}/{planned} answers already complete.', flush=True)
                result = runner(command, cwd=ROOT, env=env)
                ok, errors = coverage(run_dir)
                after = records(run_dir/'invocations.jsonl')
                if result.returncode == 0 and ok == planned and not errors:
                    print(f'Generation complete: {ok}/{planned}. Run judging separately when needed.', flush=True)
                    return 0
                budget_stop = (result.returncode == 2 and len(after) == before+1
                               and after[-1].get('state') == 'budget_exhausted')
                if errors or not budget_stop:
                    print(f'Stopped: command exit={result.returncode}, answer errors={errors}. '
                          'Inspect the output; no automatic retry.', flush=True)
                    return result.returncode if result.returncode > 0 else 1
                print(f'Budget checkpoint saved; {ok}/{planned} answers complete.', flush=True)
            print(f'Batch limit reached after {args.max_invocations} invocations. '
                  'No process left running by this wrapper; rerun explicitly for another block.', flush=True)
            return 2
        except KeyboardInterrupt:
            print('\nContinuation interrupted; no additional invocation will be started.', flush=True)
            return 130


if __name__ == '__main__':
    raise SystemExit(main())
