"""Remove saved extraction replies that failed validation, so that a rerun asks for them again.

Facts are extracted one message at a time. If a reply is invalid (for example, a fact whose scope
is null), the harness asks once more. If that reply is invalid too, the whole story fails. Both
replies are saved in CACHE, so every rerun would fail in the same way.

This tool uses only the story, status and error of each answer in RUN_DIR. For each story that
failed like this, it repeats the extraction from CACHE without sending anything, and checks that
the same message fails for the same reason. It then moves only that message's saved replies from
CACHE to RECORD (a JSON lines file, kept under runs/). Rerunning the usual command with
--retry-errors asks for them again and counts the calls as usual.

A message is asked again at most LIMIT times, counting the rounds already in RECORD. The rule is
in results/trust_curve/after_freeze_log.md (phase 3) and results/pipeline_fix/decision_log.md
(phase 4). Run this only when nothing else is using CACHE.
Exit code 0 means that a rerun will try something again, and 1 means that it will not.

    python3 scripts/retry_extraction.py --config CONFIG --data DATA --cache CACHE \\
        --run-dir RUN_DIR --record runs/.../extraction_retries.jsonl --env-file .env [--dry-run]
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.api import Cache, Client  # noqa: E402
from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.extract import extract  # noqa: E402
from memory_canvas.metrics import latest_results, read_results  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from memory_canvas.types import BudgetExceeded  # noqa: E402

LIMIT = 10
# Other errors, such as a failed connection, are not saved. A rerun tries those again anyway.
FAILED = re.compile(r'ValueError: History extraction failed: '
                    r'(?P<error>ValueError: Extraction failed for source (?P<message>\S+): (?P<reason>.*))', re.S)


class NotingCache:
    """Reads saved replies and notes which message each lookup was for. It cannot write."""
    def __init__(self, cache):
        self.cache, self.message, self.keys = cache, None, defaultdict(list)

    def get(self, key):
        self.keys[self.message].append(key)
        return self.cache.get(key)


class OfflineClient(Client):
    """Answers only from the cache. A missing reply raises BudgetExceeded before anything is sent."""
    def __init__(self, cache, counter):
        def refuse(*args):
            raise RuntimeError('This would send a request')
        super().__init__(cache, counter, {'max_api_attempts': 0}, transport=refuse)

    def complete(self, settings, messages, **options):
        self.cache.message = json.loads(messages[1]['content'])['source_id']
        return super().complete(settings, messages, **options)


def failed_messages(run_dir) -> dict:
    """{story: match} for the stories whose extraction failed after two invalid replies."""
    found = {}
    for row in latest_results(Path(run_dir) / 'results.jsonl'):
        match = FAILED.fullmatch(row.get('error') or '') if row['status'] != 'ok' else None
        if match:
            found[row['history_id']] = match
    return found


def saved_replies(history, config, cache, failure) -> list:
    """Keys of the failed message's saved replies, or none if a rerun would already try again."""
    exp = config['experiment']
    noting = NotingCache(cache)
    client = OfflineClient(noting, TokenCounter(exp.get('tokenizer'), exp.get('tokenizer_local_only', True)))
    try:
        extract(history, config, client)
    except BudgetExceeded:
        return []  # A reply is not saved.
    except ValueError as error:
        if noting.message != failure['message'] or f'ValueError: {error}' != failure['error']:
            raise RuntimeError(f'{history.id} fails in a different way from its saved replies') from error
        return noting.keys[noting.message]
    return []  # The saved replies are valid now, and only the answers are missing.


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ('--config', '--data', '--cache', '--run-dir', '--record'):
        parser.add_argument(name, required=True, type=Path)
    parser.add_argument('--env-file')
    parser.add_argument('--dry-run', action='store_true', help='Change nothing')
    args = parser.parse_args(argv)
    if args.env_file:
        load_env(args.env_file)
    if not args.cache.exists():
        parser.error(f'{args.cache} does not exist')
    config, histories = load_config(args.config), {h.id: h for h in load_histories(args.data)}
    rounds = Counter(entry['message'] for entry in read_results(args.record))
    failures = failed_messages(args.run_dir)
    removed, rerun, at_limit = {}, [], []
    cache = Cache(args.cache)
    for story, failure in sorted(failures.items()):
        message = failure['message']
        keys = saved_replies(histories[story], config, cache, failure)
        if not keys:
            rerun.append(message)
        elif rounds[message] >= LIMIT:
            at_limit.append(message)
        else:
            removed[message] = len(keys)
            if args.dry_run:
                continue
            entry = {'time_utc': datetime.now(timezone.utc).isoformat(), 'story': story, 'message': message,
                     'reason': failure['reason'], 'round': rounds[message] + 1,
                     'replies': {key: cache.get(key) for key in keys}}
            with open(args.record, 'a') as record:
                record.write(json.dumps(entry) + '\n')
            with cache.db:
                cache.db.executemany('DELETE FROM cache WHERE key=?', [(key,) for key in keys])
    cache.db.close()
    print(json.dumps({'failed_stories': len(failures),
                      'reasons': dict(Counter(f['reason'] for f in failures.values())),
                      'saved_replies_removed': removed, 'a_rerun_tries_again_anyway': rerun,
                      f'already_asked_again_{LIMIT}_times': at_limit, 'dry_run': args.dry_run}, indent=2))
    return 0 if removed or rerun else 1


if __name__ == '__main__':
    sys.exit(main())
