"""Fill a request cache in parallel so that the official run can replay it in order.

The timelines are split into shards, and --workers processes take the next shard as they
finish one. Each shard is a normal run. It reads CACHE, which nothing changes meanwhile, and
writes new replies only to its own small cache. These are then merged into CACHE. Each request
is sent once, as in a sequential run. The official run then reads its answers from CACHE in the
usual order and sends only what is missing. Shard runs stay in --work-dir, where the usage
scripts count their calls, and warm_summary.json records the wall time and throughput.

    python3 scripts/warm_cache.py --config CFG --data DATA [--selection SEL] --cache CACHE \\
        --work-dir runs/freshness/warm/NAME --env-file .env [--shards 6] [--workers 6]
"""
import argparse
from contextlib import redirect_stdout
import json
from multiprocessing import get_context
from pathlib import Path
import shutil
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.api import Cache, Client  # noqa: E402
from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.metrics import latest_results, read_results  # noqa: E402
from memory_canvas.runner import run  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from memory_canvas.types import digest  # noqa: E402


class LayeredCache(Cache):
    """Reads its own file, then a shared file opened read-only. Writes only its own file."""
    def __init__(self, path, shared):
        super().__init__(path)
        shared = Path(shared)
        self.shared = sqlite3.connect(shared.resolve().as_uri() + '?mode=ro', uri=True) if shared.exists() else None

    def get(self, key):
        found = super().get(key)
        if found is None and self.shared is not None:
            row = self.shared.execute('SELECT value FROM cache WHERE key=?', (key,)).fetchone()
            found = json.loads(row[0]) if row else None
        return found


def shard_selections(histories, chosen, shards):
    """One selection per shard, taking timelines in turn so every shard gets a mix of families."""
    dataset = digest([h.to_dict() for h in histories])
    parts = [[q.id for h in histories[i::shards] for q in h.questions if chosen is None or q.id in chosen]
             for i in range(shards)]
    return [{'dataset_sha256': dataset, 'question_ids': ids} for ids in parts if ids]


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
    config_path, data, selection, cache, shared, run_dir, env_file = job
    if env_file:
        load_env(env_file)
    config = load_config(config_path)
    exp = config['experiment']
    counter = TokenCounter(exp.get('tokenizer'), exp.get('tokenizer_local_only', True))
    client = Client(LayeredCache(cache, shared), counter, config.get('budget'))
    with open(run_dir.with_suffix('.log'), 'w') as log, redirect_stdout(log):
        run(config, data, run_dir, selection_path=selection, client=client, retry_errors=True)
    rows = latest_results(run_dir / 'results.jsonl')
    used = read_results(run_dir / 'invocations.jsonl')[-1]
    return {'rows': len(rows), 'errors': [r['error'] for r in rows if r['status'] != 'ok'],
            'attempts': used['physical_api_attempts'], 'busy_seconds': used['seconds'],
            **used['physical_success_usage']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ('--config', '--data', '--cache', '--work-dir'):
        parser.add_argument(name, required=True, type=Path)
    parser.add_argument('--selection', type=Path)
    parser.add_argument('--env-file')
    parser.add_argument('--shards', type=int, default=6)
    parser.add_argument('--workers', type=int, help='Processes at once (default: one per shard)')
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
        jobs.append((args.config, args.data, selection_path, cache, args.cache, args.work_dir / f'shard-{i}',
                     args.env_file))
    started = time.monotonic()
    workers = min(args.workers or len(jobs), len(jobs))
    with get_context('spawn').Pool(workers) as pool:
        results = list(pool.imap_unordered(run_shard, jobs, chunksize=1))
    seconds = time.monotonic() - started
    failures = [error for result in results for error in result['errors']]
    added = merge_caches(args.cache, [job[3] for job in jobs])
    for job in jobs:
        shutil.move(job[3], job[3].with_suffix('.merged.sqlite'))
    total = {key: sum(r[key] for r in results) for key in ('rows', 'attempts', 'input_tokens', 'output_tokens')}
    busy = sum(r['busy_seconds'] for r in results)
    summary = {'shards': len(jobs), 'workers': workers, **total, 'failed_rows': len(failures),
               'cache_entries_added': added, 'wall_seconds': round(seconds, 1),
               'attempts_per_second': round(total['attempts'] / seconds, 3),
               # Time workers spent inside runs. At the end of a short step, some wait for the last shard.
               'busy_seconds': round(busy, 1), 'worker_use': round(busy / (workers * seconds), 3),
               'failures': sorted(set(failures))[:5]}
    (args.work_dir / 'warm_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps(summary))
    # Failed rows are not cached, so the official run sends those requests again.
    return 0


if __name__ == '__main__':
    sys.exit(main())
