"""Fill a request cache in parallel so that the official run can replay it in order.

The timelines are split into shards. Each shard is a normal run in its own process, with its
own copy of the cache, so nothing is shared while requests are in flight. The copies are then
merged into CACHE. Each request is sent once, as in a sequential run. The official run
(run_freshness.sh) then reads its answers from CACHE in the usual order and sends only what
is missing. Shard runs stay in --work-dir, where freshness_usage.py counts their calls.

    python3 scripts/warm_cache.py --config CFG --data DATA [--selection SEL] --cache CACHE \\
        --work-dir runs/freshness/warm/NAME --env-file .env [--shards 6]
"""
import argparse
from contextlib import redirect_stdout
import json
from multiprocessing import get_context
from pathlib import Path
import shutil
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.metrics import latest_results  # noqa: E402
from memory_canvas.runner import run  # noqa: E402
from memory_canvas.types import digest  # noqa: E402


def shard_selections(histories, chosen, shards):
    """One selection per shard, taking timelines in turn so every shard gets a mix of families."""
    dataset = digest([h.to_dict() for h in histories])
    parts = [[q.id for h in histories[i::shards] for q in h.questions if chosen is None or q.id in chosen]
             for i in range(shards)]
    return [{'dataset_sha256': dataset, 'question_ids': ids} for ids in parts if ids]


def copy_cache(source, target):
    if source.exists():
        with sqlite3.connect(source) as a, sqlite3.connect(target) as b:
            a.backup(b)
        a.close()
        b.close()


def merge_caches(target, sources):
    """Add entries that target does not have yet; return how many were added."""
    db = sqlite3.connect(target)
    db.execute('CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
    before = db.execute('SELECT count(*) FROM cache').fetchone()[0]
    for source in sources:
        db.execute('ATTACH DATABASE ? AS part', (str(source),))
        with db:
            db.execute('INSERT OR IGNORE INTO cache SELECT key, value FROM part.cache')
        db.execute('DETACH DATABASE part')
    after = db.execute('SELECT count(*) FROM cache').fetchone()[0]
    db.close()
    return after - before


def run_shard(job):
    config, data, selection, cache, run_dir, env_file = job
    if env_file:
        load_env(env_file)
    with open(run_dir.with_suffix('.log'), 'w') as log, redirect_stdout(log):
        run(load_config(config), data, run_dir, cache, selection, retry_errors=True)
    rows = latest_results(run_dir / 'results.jsonl')
    return run_dir.name, len(rows), [r['error'] for r in rows if r['status'] != 'ok']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ('--config', '--data', '--cache', '--work-dir'):
        parser.add_argument(name, required=True, type=Path)
    parser.add_argument('--selection', type=Path)
    parser.add_argument('--env-file')
    parser.add_argument('--shards', type=int, default=6)
    args = parser.parse_args(argv)
    histories = load_histories(args.data)
    chosen = set(json.loads(args.selection.read_text())['question_ids']) if args.selection else None
    selections = shard_selections(histories, chosen, args.shards)
    args.work_dir.mkdir(parents=True, exist_ok=True)
    args.cache.parent.mkdir(parents=True, exist_ok=True)
    jobs = []
    for i, selection in enumerate(selections):
        selection_path, cache = args.work_dir / f'shard-{i}.json', args.work_dir / f'shard-{i}.sqlite'
        selection_path.write_text(json.dumps(selection))
        if not cache.exists():
            copy_cache(args.cache, cache)
        jobs.append((args.config, args.data, selection_path, cache, args.work_dir / f'shard-{i}', args.env_file))
    with get_context('spawn').Pool(len(jobs)) as pool:
        results = pool.map(run_shard, jobs, chunksize=1)
    failures = [error for _, _, errors in results for error in errors]
    added = merge_caches(args.cache, [job[3] for job in jobs])
    for job in jobs:
        shutil.move(job[3], job[3].with_suffix('.merged.sqlite'))
    print(json.dumps({'shards': len(jobs), 'rows': sum(n for _, n, _ in results), 'failed_rows': len(failures),
                      'cache_entries_added': added, 'failures': sorted(set(failures))[:5]}))
    # Failed rows are not cached, so the official run sends those requests again.
    return 0


if __name__ == '__main__':
    sys.exit(main())
