"""How Raj's extractor stored trips, and whether that predicted during-trip answers.

Reads the saved runs (results.jsonl + stores/) and never calls a model. For every during-trip
probe whose right action is a city search, it records how the needed city and dates were
extracted (`single` and `combined` as in memory_canvas.error_attribution) and whether the
reader got that probe right.

    python3 scripts/attribution_details.py --data data/prepared/retention-test.jsonl \\
        --output results/freshness/extraction_details.json --run CONDITION=RUN_DIR ...
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.error_attribution import has_memory  # noqa: E402
from memory_canvas.metrics import latest_results  # noqa: E402
from memory_canvas.reader import ACTION_METRIC  # noqa: E402
from memory_canvas.types import Fact, digest  # noqa: E402


def classify(facts, city, day):
    if has_memory(facts, 'stay', city, day, 'single', None):
        return 'one record has the city and dates'
    if has_memory(facts, 'stay', city, day, 'combined', None):
        return 'split across records from one message'
    return 'city and dates not both extracted'


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--run', action='append', required=True, metavar='CONDITION=RUN_DIR')
    args = parser.parse_args()
    histories, out = load_histories(args.data), {}
    for item in args.run:
        condition, _, run_dir = item.partition('=')
        rows = {r['question_id']: r for r in latest_results(Path(run_dir) / 'results.jsonl')
                if r['condition'] == condition and r.get('replicate', 0) == 0}
        counts = Counter()
        for history in histories:
            saved = json.loads((Path(run_dir) / 'stores' / f'{digest(history.id)[:24]}.json').read_text())
            facts = [Fact(**f) for f in saved['facts']]
            for q in history.questions:
                city = q.answers[0].partition(': ')[2]
                if q.metric != ACTION_METRIC or q.category != 'during' or not city:
                    continue
                known = [f for f in facts if not f.observed_at or f.observed_at <= q.date]
                counts[classify(known, city, q.date[:10]), rows[q.id]['score'] == 1] += 1
        out[condition] = {kind: {'right': counts[kind, True], 'probes': counts[kind, True] + counts[kind, False]}
                          for kind in ('one record has the city and dates', 'split across records from one message',
                                       'city and dates not both extracted')}
    args.output.write_text(json.dumps(out, indent=2) + '\n')
    print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
