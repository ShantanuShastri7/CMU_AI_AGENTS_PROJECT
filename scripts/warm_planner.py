"""Send each different planner request once, in parallel, before warm_cache.py runs a planner config.

Timelines that ask the same question on the same date send the same planner request. If two of
warm_cache.py's pieces send it at the same time, they can get different plans, and the merged cache
keeps only one. The other piece's reader requests are then not in the cache, and the official run
sends them again one at a time. With every plan saved first, all pieces use the same plans, as in
a sequential run. No request changes. Requests that fail are left for the later steps.

    python3 scripts/warm_planner.py --config CFG --data DATA --cache CACHE --work-dir DIR \\
        --env-file .env [--workers 64]

Like warm_cache.py, each worker reads CACHE and writes only its own small cache. These are merged at
the end. Each piece's invocations.jsonl counts its calls for the usage scripts. A piece folder keeps
its finished cache as cache.merged.sqlite. Rerunning sends only what is still missing.
"""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from multiprocessing import get_context
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from memory_canvas.api import Client  # noqa: E402
from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.extract import plan  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from warm_cache import LayeredCache, merge_caches  # noqa: E402


def different_questions(histories) -> list:
    """One question for each different planner request, which holds only the question and its date."""
    found = {}
    for history in histories:
        for question in history.questions:
            found.setdefault((question.text, question.date), question)
    return list(found.values())


def run_piece(job) -> dict:
    config_path, questions, shared, folder, env_file = job
    if env_file:
        load_env(env_file)
    config = load_config(config_path)
    exp = config['experiment']
    counter = TokenCounter(exp.get('tokenizer'), exp.get('tokenizer_local_only', True))
    folder.mkdir(parents=True, exist_ok=True)
    client = Client(LayeredCache(folder / 'cache.sqlite', shared), counter, config.get('budget'))
    started, failures = time.monotonic(), []
    for question in questions:
        try:
            plan(question, config, client)
        except Exception as error:  # the later steps try it again
            failures.append(f'{type(error).__name__}: {error}')
    with (folder / 'invocations.jsonl').open('a') as handle:
        handle.write(json.dumps({'time_utc': datetime.now(timezone.utc).isoformat(), 'stage': 'planner requests',
                                 'seconds': time.monotonic() - started, 'physical_api_attempts': client.attempts,
                                 'physical_success_usage': asdict(client.physical_usage),
                                 'cache_hits': client.cache_hits}) + '\n')
    client.cache.db.close()
    if client.cache.shared is not None:
        client.cache.shared.close()
    return {'questions': len(questions), 'attempts': client.attempts, 'failures': failures}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ('--config', '--data', '--cache', '--work-dir'):
        parser.add_argument(name, required=True, type=Path)
    parser.add_argument('--env-file')
    parser.add_argument('--workers', type=int, default=64)
    args = parser.parse_args(argv)
    if load_config(args.config)['experiment'].get('planner', 'rules') != 'llm':
        parser.error(f'{args.config} does not use the LLM planner')
    histories = load_histories(args.data)
    questions = different_questions(histories)
    args.cache.parent.mkdir(parents=True, exist_ok=True)
    workers = min(args.workers, len(questions))
    jobs = [(args.config, questions[i::workers], args.cache, args.work_dir / f'piece-{i}', args.env_file)
            for i in range(workers)]
    started = time.monotonic()
    with get_context('spawn').Pool(workers) as pool:
        results = list(pool.imap_unordered(run_piece, jobs, chunksize=1))
    caches = [job[3] / 'cache.sqlite' for job in jobs]
    added = merge_caches(args.cache, caches)
    for cache in caches:
        shutil.move(cache, cache.with_suffix('.merged.sqlite'))
    failures = [failure for result in results for failure in result['failures']]
    print(json.dumps({'planner_requests': sum(len(h.questions) for h in histories),
                      'different_planner_requests': len(questions), 'workers': workers,
                      'attempts': sum(r['attempts'] for r in results), 'cache_entries_added': added,
                      'failed_requests': len(failures), 'failures': sorted(set(failures))[:5],
                      'wall_seconds': round(time.monotonic() - started, 1)}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
