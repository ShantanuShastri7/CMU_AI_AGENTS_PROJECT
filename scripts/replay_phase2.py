"""Check that phase 2's test results still reproduce from its saved replies with the current code.

Replays the six phase 2 test runs from a copy of their request cache. Nothing can be sent: no
attempts are allowed and the transport refuses. It compares every row with the saved run and
rebuilds both committed summaries. It exits with an error if anything differs. Needs the phase 2
folders in runs/ (not in git).

    python3 scripts/replay_phase2.py --env-file .env --output results/trust_curve/phase2_replay.json
"""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.api import Cache, Client  # noqa: E402
from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.freshness_report import build  # noqa: E402
from memory_canvas.metrics import latest_results  # noqa: E402
from memory_canvas.runner import code_fingerprint, run  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402

SAVED = ROOT / 'runs/freshness/test-r1'
DATA = ROOT / 'data/freshness/test.jsonl'
IGNORED = {'latency_seconds', 'cache_hits_in_execution'}  # timing, not results
# The summaries record the code they were built with, which is expected to change.
SUMMARY_IGNORED = {'code_sha256'}


def refuse(*args, **kwargs):
    raise RuntimeError('A request was not in the saved cache; nothing was sent')


def rows(run_dir):
    return {(r['question_id'], r['condition'], r['replicate']): {k: v for k, v in r.items() if k not in IGNORED}
            for r in latest_results(run_dir / 'results.jsonl')}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--env-file', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    load_env(args.env_file)
    work = ROOT / 'runs/trust_curve/phase2-replay'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    shutil.copy(ROOT / 'runs/freshness/cache-test.sqlite', work / 'cache.sqlite')
    histories = load_histories(DATA)
    out = {'code_sha256': code_fingerprint(), 'runs': {}, 'summaries': {}}
    for name, prefix in (('open_ended', ''), ('top32', 'top32_')):
        runs = {}
        for variant, config_name in (('baseline', 'baseline_x3'), ('status', 'status_x3'), ('status_hint', 'status_hint')):
            config = load_config(ROOT / f'configs/freshness/{prefix}{config_name}.toml')
            client = Client(Cache(work / 'cache.sqlite'), TokenCounter(), {'max_api_attempts': 0}, transport=refuse)
            runs[variant] = work / f'{name}-{variant}'
            with redirect_stdout(io.StringIO()):
                run(config, DATA, runs[variant], client=client, selection_path=None if variant == 'baseline'
                    else ROOT / 'data/freshness/test_actions.json')
            saved, replayed = rows(SAVED / f'{name}-{variant}'), rows(runs[variant])
            different = [key for key in saved if replayed.get(key) != saved[key]]
            out['runs'][f'{name}-{variant}'] = {'saved_rows': len(saved), 'replayed_rows': len(replayed),
                                               'different_rows': len(different), 'requests_sent': client.attempts}
        rebuilt = build('open_ended', histories, runs, ('C2', 'status_hint', 'matched_pair') if name == 'open_ended' else None)
        committed = json.loads((ROOT / f'results/freshness/test_r1_{name}_summary.json').read_text())
        rebuilt = json.loads(json.dumps(rebuilt))
        out['summaries'][name] = {'different_fields': sorted(
            key for key in set(rebuilt) | set(committed)
            if key not in SUMMARY_IGNORED and rebuilt.get(key) != committed.get(key))}
    failed = [k for k, r in out['runs'].items() if r['different_rows'] or r['requests_sent']
              or r['saved_rows'] != r['replayed_rows']] + [k for k, s in out['summaries'].items() if s['different_fields']]
    out['reproduced'] = not failed
    args.output.write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=2))
    if failed:
        print('DID NOT REPRODUCE:', ', '.join(failed), file=sys.stderr)
    return bool(failed)


if __name__ == '__main__':
    sys.exit(main())
