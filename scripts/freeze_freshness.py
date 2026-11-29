"""Record everything fixed before the test runs, or check that nothing has changed since.

    python3 scripts/freeze_freshness.py write
    python3 scripts/freeze_freshness.py check [--run-dir RUN_DIR ...]

`write` saves results/freshness/frozen.json and refuses to replace it. `check` compares the
current wording, configs, test data and memory_canvas code with it. With --run-dir it also
checks that a finished run used that code, and a config that matches its frozen file.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.config import load_config  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.retention_suite import build_histories as raj_histories  # noqa: E402
from memory_canvas.runner import code_fingerprint  # noqa: E402
from memory_canvas.types import digest  # noqa: E402
from memory_canvas.variants import HINT_SENTENCE, STATUS_SENTENCE  # noqa: E402

FROZEN = ROOT / 'results/freshness/frozen.json'
FILES = ('data/freshness/test.jsonl', 'data/freshness/test_actions.json', 'data/freshness/development.jsonl',
         'data/freshness/development_actions.json', 'results/freshness/wording_log.md')


def state() -> dict:
    configs = sorted((ROOT / 'configs/freshness').glob('*.toml'))
    files = [*(ROOT / name for name in FILES), *configs]
    return {
        'primary_comparison': 'status_hint vs baseline, matched-pair accuracy, full-archive C2 (top 8)',
        'wording': {'status': STATUS_SENTENCE, 'status_hint_adds': HINT_SENTENCE},
        'code_sha256': code_fingerprint(),
        'datasets': {name: digest([h.to_dict() for h in load_histories(ROOT / f'data/freshness/{name}.jsonl')])
                     for name in ('development', 'test')},
        'file_sha256': {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
        # Parent files matter too, so record what each config resolves to.
        'config_sha256': {f.stem: digest(load_config(f)) for f in configs},
        'raj_test_set_unchanged': digest(load_raj_test()) == RAJ_TEST_DIGEST,
    }


RAJ_TEST_DIGEST = '1498d3ecba2939ae78e6493f6527117f1a2b40c8b8b0f915278d8155c5371788'


def load_raj_test() -> list[dict]:
    """Raj's test set as the runner sees it: regenerated, with dates normalised on loading."""
    from memory_canvas.types import timestamp
    histories = raj_histories('test')
    for h in histories:
        for s in h.sessions:
            s.observed_at = timestamp(s.observed_at)
        for q in h.questions:
            q.date = timestamp(q.date)
    return [h.to_dict() for h in histories]


def differences(frozen: dict, current: dict, prefix='') -> list[str]:
    out = []
    for key in sorted(set(frozen) | set(current)):
        a, b = frozen.get(key), current.get(key)
        if isinstance(a, dict) and isinstance(b, dict):
            out += differences(a, b, f'{prefix}{key}: ')
        elif a != b:
            out.append(f'{prefix}{key}')
    return out


def check_run(run_dir: Path, frozen: dict) -> list[str]:
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    problems = []
    if manifest['code_sha256'] != frozen['code_sha256']:
        problems.append(f'{run_dir}: code differs from the frozen code')
    if digest(manifest['config']) not in frozen['config_sha256'].values():
        problems.append(f'{run_dir}: config matches no frozen config')
    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('write', 'check'))
    parser.add_argument('--run-dir', type=Path, action='append', default=[])
    args = parser.parse_args(argv)
    if args.command == 'write':
        if FROZEN.exists():
            print(f'{FROZEN} already exists; frozen choices are not replaced', file=sys.stderr)
            return 1
        commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True)
        FROZEN.write_text(json.dumps({'frozen_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                                      'git_commit_before_freeze': commit.stdout.strip(), **state()}, indent=2) + '\n')
        print(f'Wrote {FROZEN.relative_to(ROOT)}')
        return 0
    frozen = json.loads(FROZEN.read_text())
    problems = [f'changed since the freeze: {name}' for name in differences(
        {k: v for k, v in frozen.items() if k not in ('frozen_utc', 'git_commit_before_freeze')}, state())]
    for run_dir in args.run_dir:
        problems += check_run(run_dir, frozen)
    print('\n'.join(problems) or f'Everything matches the freeze of {frozen["frozen_utc"]}.')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
