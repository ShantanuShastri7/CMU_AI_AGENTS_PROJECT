"""Exploratory: what the reader's saved reasoning says on test probes where a stay is over.

Not a pre-declared analysis and not a test of cause. For the day-21 probes of short_stay and
past_mention (20 per version), full archive, replicate 0, it counts how often the reasoning
mentions C2's own `status: applicable` field and how often it repeats that the status is
reliable, and how many of those replies searched the stay city. It rebuilds each request from
the saved facts and reads the saved replies from the test cache; a request that is not in the
cache stops the script, so nothing is sent. Needs the run folders in runs/ (not in git).

    python3 scripts/reasoning_mentions.py --env-file .env --output results/freshness/reasoning_mentions.json
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.api import Cache, Client  # noqa: E402
from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.extract import plan  # noqa: E402
from memory_canvas.freshness_suite import STALE_FAMILIES, family_of  # noqa: E402
from memory_canvas.memory import FactCanvas  # noqa: E402
from memory_canvas.metrics import latest_results  # noqa: E402
from memory_canvas.reader import answer  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from memory_canvas.types import Fact, digest  # noqa: E402

FLAG = re.compile(r'status.{0,40}applicable|applicable.{0,20}status', re.I)
RELIABLE = re.compile(r'reliable', re.I)
QUOTES = (('baseline', 'short_stay', 5), ('status', 'short_stay', 5), ('status_hint', 'short_stay', 5))


def refuse(*args, **kwargs):
    raise RuntimeError('This request is not in the cache; nothing was sent')


def replies(histories, name, variant, cache):
    """Yield (family, replica, decision, reasoning) for every day-21 probe of the stale families."""
    prefix = 'top32_' if name == 'top32' else ''
    config = load_config(ROOT / f'configs/freshness/{prefix}{variant}.toml')
    run_dir = ROOT / f'runs/freshness/test-r1/{name}-{variant}'
    saved = {r['question_id']: r for r in latest_results(run_dir / 'results.jsonl')
             if r['condition'] == 'C2' and r['replicate'] == 0}
    exp = config['experiment']
    client = Client(cache, TokenCounter(), {'max_api_attempts': 0}, transport=refuse)
    send, seen = client.complete, []
    client.complete = lambda *a, **k: seen.append(send(*a, **k)) or seen[-1]
    for history in histories:
        family, replica = family_of(history)
        if family not in STALE_FAMILIES:
            continue
        question = next(q for q in history.questions if q.category == 'later')
        store = json.loads((run_dir / 'stores' / f'{digest(history.id)[:24]}.json').read_text())
        canvas = FactCanvas(history, [Fact(**f) for f in store['facts']], TokenCounter(), exp['memory_tokens'],
                            exp['top_k'], exp['raw_chunk_chars'])
        query_plan, _ = plan(question, config, client)
        seen.clear()
        decision, *_ = answer(question, query_plan, canvas, 'C2', config, client, 0)
        if decision != saved[question.id]['prediction']:
            raise RuntimeError(f'{question.id}: replayed decision differs from the saved run')
        message = seen[-1].message
        yield family, replica, decision, message.get('reasoning_content') or message.get('reasoning') or ''


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--env-file', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    load_env(args.env_file)
    histories = load_histories(ROOT / 'data/freshness/test.jsonl')
    cache = Cache(ROOT / 'runs/freshness/cache-test.sqlite')
    out = {'what': __doc__.strip().split('\n\n')[1], 'counts': {}, 'endings': {}}
    for name, label in (('open_ended', 'full archive, top 8'), ('top32', 'full archive, top 32')):
        out['counts'][label] = {}
        for variant in ('baseline', 'status', 'status_hint'):
            rows = list(replies(histories, name, variant, cache))

            def among(pattern):
                hits = [d.startswith('search') for _, _, d, text in rows if pattern.search(text)]
                return {'replies': len(hits), 'searched': sum(hits)}

            out['counts'][label][variant] = {
                'replies': len(rows), 'searched': sum(d.startswith('search') for _, _, d, _ in rows),
                'mention_applicable_flag': among(FLAG), 'mention_reliable': among(RELIABLE)}
            if name == 'open_ended':
                for family, replica, decision, text in rows:
                    if (variant, family, replica) in QUOTES:
                        out['endings'][f'{variant}, {family}-{replica:02}'] = {
                            'decision': decision, 'last_400_characters': ' '.join(text.split())[-400:]}
    args.output.write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
