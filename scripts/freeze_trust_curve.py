"""Record everything fixed before the phase 3 test runs, or check that nothing has changed since.

    python3 scripts/freeze_trust_curve.py write
    python3 scripts/freeze_trust_curve.py check [--run-dir RUN_DIR ...]

`write` saves results/trust_curve/frozen.json and refuses to replace it. `check` compares the
current versions, declared tests, sizes, replicate subset, test data, configs and memory_canvas
code with it. With --run-dir it also checks that a finished run used that code and a frozen config.
"""
import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from freeze_freshness import check_run, differences  # noqa: E402  (this folder is on the path)
from memory_canvas.config import load_config  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.freshness_suite import NO_FOLLOWUP, probe_day, trust_story  # noqa: E402
from memory_canvas.runner import code_fingerprint  # noqa: E402
from memory_canvas.trust_curve_report import MCNEMAR_DAY, PRIMARY, REPLICATED, RESAMPLES, SECONDARY, SEED  # noqa: E402
from memory_canvas.types import digest  # noqa: E402
from memory_canvas.variants import ACTION_VERSIONS  # noqa: E402

FROZEN = ROOT / 'results/trust_curve/frozen.json'
DATA = ROOT / 'data/trust_curve'
FILES = ('development.jsonl', 'test.jsonl', 'test_subset.json')
UNCHECKED = ('frozen_utc', 'git_commit_before_freeze')


def state() -> dict:
    configs = sorted((ROOT / 'configs/trust_curve').glob('*.toml'))
    files = [DATA / name for name in FILES] + configs + [ROOT / 'results/trust_curve/wording_log.md']
    stories = {split: load_histories(DATA / f'{split}.jsonl') for split in ('development', 'test')}
    subset = json.loads((DATA / 'test_subset.json').read_text())
    return {
        'versions': {name: asdict(version) for name, version in ACTION_VERSIONS.items()},
        'declared_tests': {'primary': [list(t) for t in PRIMARY], 'secondary': [list(t) for t in SECONDARY],
                           'mcnemar_day': MCNEMAR_DAY, 'bootstrap_resamples': RESAMPLES, 'bootstrap_seed': SEED},
        'probe_days': {split: {name: sorted({probe_day(q) for h in histories for q in h.questions
                                             if (trust_story(h)[1] == NO_FOLLOWUP) == main})
                               for name, main in (('main', True), ('follow_up', False))}
                       for split, histories in stories.items()},
        'stories': {split: dict(sorted(Counter('/'.join(trust_story(h)[:2]) for h in histories).items()))
                    for split, histories in stories.items()},
        'replicates': {'versions': list(REPLICATED), 'replicates': 3, 'seed': subset['seed'],
                       'stories': len(subset['history_ids']), 'probes': len(subset['question_ids'])},
        'code_sha256': code_fingerprint(),
        'datasets': {split: digest([h.to_dict() for h in histories]) for split, histories in stories.items()},
        'file_sha256': {str(f.relative_to(ROOT)): hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
        'config_sha256': {f.stem: digest(load_config(f)) for f in configs},
    }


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
                                      'git_commit_before_freeze': commit.stdout.strip(), **state()}, indent=1) + '\n')
        print(f'Wrote {FROZEN.relative_to(ROOT)}')
        return 0
    frozen = json.loads(FROZEN.read_text())
    current = json.loads(json.dumps(state()))
    problems = [f'changed since the freeze: {name}' for name in
                differences({k: v for k, v in frozen.items() if k not in UNCHECKED}, current)]
    for run_dir in args.run_dir:
        problems += check_run(run_dir, frozen)
    print('\n'.join(problems) or f'Everything matches the freeze of {frozen["frozen_utc"]}.')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
