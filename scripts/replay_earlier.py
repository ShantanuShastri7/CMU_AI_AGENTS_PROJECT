"""Check that earlier test runs still replay exactly from their saved replies with the current code.

For each saved run, it takes the config and questions from the run's manifest, replays them from a
copy of that run's request cache, and compares every saved field of every row, and every stored
fact. Rows made by newer code can have extra fields. Those are listed but do not count as differences.
Nothing can be sent: no attempts are allowed, the transport refuses, and the keys are placeholders.
Model names and hosts come from the manifests, so it needs no .env file. It covers Raj's three test
runs and the test runs of phases 1 to 3. The saved runs and caches stay as they are. They are in
runs/ and .cache/, which are not in git.

    python3 scripts/replay_earlier.py --output results/pipeline_fix/earlier_replay.json [--only raj ...]
"""
import argparse
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.api import Cache, Client  # noqa: E402
from memory_canvas.config import resolve_model  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.metrics import latest_results  # noqa: E402
from memory_canvas.runner import code_fingerprint, run  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from memory_canvas.types import digest  # noqa: E402

VERSIONS = ('baseline', 'status', 'status_plain', 'status_no_applicable', 'hint_only', 'status_hint',
            'status_hint_notool')
IGNORED = {'latency_seconds', 'cache_hits_in_execution'}  # timing, not results
CBT = [(f'{name}-{variant}', data, f'.cache/cbt-test-{variant.removesuffix("-x3")}.sqlite')
       for name, data in (('lme-test', 'data/prepared/lme-s-opaque.jsonl'), ('se-test', 'data/prepared/se-lme.jsonl'))
       for variant in ('baseline', 'age', 'neutral', 'doubt', 'confirm', 'baseline-x3', 'confirm-x3')]
# group -> [(saved run, its stories, its request cache)]
GROUPS = {
    'raj': [(f'runs/retention-fireworks-test-v3/{label}', 'data/prepared/retention-test.jsonl',
             'runs/retention-fireworks-test/requests.sqlite') for label in ('reference', 'tight', 'roomy')],
    'phase1': [(f'runs/cbt/{name}', data, cache) for name, data, cache in CBT],
    'phase2': [(f'runs/freshness/test-r1/{suite}-{variant}', 'data/freshness/test.jsonl',
                'runs/freshness/cache-test.sqlite')
               for suite in ('open_ended', 'top32') for variant in ('baseline', 'status', 'status_hint')],
    'phase3': [(f'runs/trust_curve/test-r1/{name}', 'data/trust_curve/test.jsonl', 'runs/trust_curve/cache-test.sqlite')
               for name in (*VERSIONS, 'baseline_x3', 'status_x3', 'status_hint_x3')],
}


def refuse(*args, **kwargs):
    raise RuntimeError('A request was not in the saved cache; nothing was sent')


def saved_environment(manifest) -> dict:
    """The environment variables this run's models read, with a placeholder instead of any key."""
    values = {}
    for role, used in manifest['models'].items():
        settings = resolve_model(manifest['config'], role)
        for name, value in (('base_url_env', used['endpoint']), ('model_env', used['model']),
                            ('api_key_env', 'replay-only-placeholder')):
            if settings.get(name):
                values[settings[name]] = value
    return values


def results(run_dir: Path) -> dict:
    return {(r['question_id'], r['condition'], r.get('replicate', 0)): {k: v for k, v in r.items() if k not in IGNORED}
            for r in latest_results(run_dir / 'results.jsonl')}


def stores(run_dir: Path) -> dict:
    return {p.name: json.loads(p.read_text()) for p in sorted((run_dir / 'stores').glob('*.json'))}


def replay(saved: Path, data: Path, cache: Path, work: Path, histories) -> dict:
    manifest = json.loads((saved / 'manifest.json').read_text())
    config, exp = manifest['config'], manifest['config']['experiment']
    selection = work / f'{saved.name}-selection.json'
    selection.write_text(json.dumps({'dataset_sha256': digest([h.to_dict() for h in histories]),
                                     'question_ids': manifest['selected_question_ids']}))
    client = Client(Cache(cache), TokenCounter(exp.get('tokenizer'), exp.get('tokenizer_local_only', True)),
                    {'max_api_attempts': 0}, transport=refuse)
    environment = saved_environment(manifest)
    previous = {name: os.environ.get(name) for name in environment}
    os.environ.update(environment)
    try:
        with redirect_stdout(io.StringIO()):
            run(config, data, work / saved.name, client=client, selection_path=selection)
    finally:
        client.cache.db.close()
        for name, value in previous.items():
            os.environ.pop(name) if value is None else os.environ.update({name: value})
    before, after = results(saved), results(work / saved.name)
    old_stores, new_stores = stores(saved), stores(work / saved.name)
    missing = object()
    changed = {key: [field for field, value in row.items() if after.get(key, {}).get(field, missing) != value]
               for key, row in before.items()}
    added = {field for key, row in before.items() for field in set(after.get(key, {})) - set(row)}
    return {'saved_rows': len(before), 'replayed_rows': len(after),
            'different_rows': sum(map(bool, changed.values())),
            'different_fields': sorted({field for fields in changed.values() for field in fields}),
            'fields_added_since': sorted(added), 'saved_fact_stores': len(old_stores),
            'different_fact_stores': sum(new_stores.get(name) != value for name, value in old_stores.items()),
            'dataset_matches': json.loads((work / saved.name / 'manifest.json').read_text())['dataset_sha256']
            == manifest['dataset_sha256'], 'requests_sent': client.attempts}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--only', nargs='+', choices=GROUPS, default=list(GROUPS))
    args = parser.parse_args()
    out = {'code_sha256': code_fingerprint(), 'groups': {}}
    loaded = {}
    with tempfile.TemporaryDirectory(dir=ROOT / 'runs', prefix='replay-') as folder:
        for group in args.only:
            out['groups'][group] = {}
            for saved, data, cache in GROUPS[group]:
                work = Path(folder) / group
                work.mkdir(exist_ok=True)
                copy = work / f'{Path(cache).stem}.sqlite'
                if not copy.exists():
                    shutil.copy(ROOT / cache, copy)
                    copy.chmod(0o600)
                if data not in loaded:
                    loaded = {data: load_histories(ROOT / data)}  # keep one dataset in memory at a time
                result = replay(ROOT / saved, ROOT / data, copy, work, loaded[data])
                out['groups'][group][saved] = result
                print(f"{saved}: {result['different_rows']} of {result['saved_rows']} rows and "
                      f"{result['different_fact_stores']} of {result['saved_fact_stores']} fact stores differ",
                      flush=True)
    runs = [r for group in out['groups'].values() for r in group.values()]
    out['total'] = {key: sum(r[key] for r in runs) for key in ('saved_rows', 'different_rows', 'saved_fact_stores',
                                                               'different_fact_stores', 'requests_sent')}
    out['reproduced'] = all(r['saved_rows'] == r['replayed_rows'] and not r['different_rows'] and r['dataset_matches']
                            and not r['different_fact_stores'] and not r['requests_sent'] for r in runs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps({'total': out['total'], 'reproduced': out['reproduced']}))
    return 0 if out['reproduced'] else 1


if __name__ == '__main__':
    sys.exit(main())
