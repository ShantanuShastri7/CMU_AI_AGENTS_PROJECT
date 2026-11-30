"""Record everything fixed before the phase 4 test runs, or check that nothing has changed since.

    python3 scripts/freeze_pipeline_fix.py write
    python3 scripts/freeze_pipeline_fix.py check [--run-dir RUN_DIR ...]

`write` saves results/pipeline_fix/frozen.json and refuses to replace it. `check` compares the
current E1 sentence, retrieval rules, configs, stories, replicate quarter, declared tests, decision
log and memory_canvas code with it. With --run-dir it also checks that a finished run used that
code and a frozen config.
"""
import argparse
from collections import Counter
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
from memory_canvas.extract import DATED_STAY_SENTENCE  # noqa: E402
from memory_canvas.memory import MAX_PINNED_RECORDS  # noqa: E402
from memory_canvas.pipeline_report import CONFIGS, PRIMARY, REPLICATED, RESAMPLES, SECONDARY, SEED  # noqa: E402
from memory_canvas.pipeline_suite import FRESH_SPLITS  # noqa: E402
from memory_canvas.runner import code_fingerprint  # noqa: E402
from memory_canvas.types import digest  # noqa: E402

FROZEN = ROOT / 'results/pipeline_fix/frozen.json'
DATA = ROOT / 'data/pipeline_fix'
FILES = ('development.jsonl', 'test.jsonl', 'test_subset.json')
UNCHECKED = ('frozen_utc', 'git_commit_before_freeze')


def state() -> dict:
    configs = sorted((ROOT / 'configs/pipeline_fix').glob('*.toml'))
    files = [DATA / name for name in FILES] + configs + [ROOT / 'results/pipeline_fix/decision_log.md',
                                                         ROOT / 'results/pipeline_fix/sizing.json']
    stories = {split: load_histories(DATA / f'{split}.jsonl') for split in ('development', 'test')}
    subset = json.loads((DATA / 'test_subset.json').read_text())
    return {
        'e1_sentence': DATED_STAY_SENTENCE, 'max_pinned_records': MAX_PINNED_RECORDS, 'configs': CONFIGS,
        'declared_tests': {'primary': [list(t) for t in PRIMARY], 'secondary': [list(t) for t in SECONDARY],
                           'bootstrap_resamples': RESAMPLES, 'bootstrap_seed': SEED},
        'fresh_splits': {name: {**spec, 'start': spec['start'].isoformat()} for name, spec in FRESH_SPLITS.items()},
        'timelines_by_scenario': {split: dict(sorted(Counter(h.source for h in histories).items()))
                                  for split, histories in stories.items()},
        'replicates': {'configs': list(REPLICATED), 'replicates': 3, 'seed': subset['seed'],
                       'timelines': len(subset['history_ids']), 'probes': len(subset['question_ids'])},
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
