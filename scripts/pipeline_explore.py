"""Exploratory look at phase 4's test results. Not declared in advance, and no tests are attached.

It was written after the main results were known, to show where they came from:
    - during-trip accuracy, by scenario
    - stale calls, by scenario and phase
    - historical recall: was the right city shown, and was the answer right when it was and was not?
    - cancelled and overlapping plans: on the during-trip question date, would C2 still show a dated
      record of the original city that covers that date, was one shown, and was that city searched?
A record "names" a city by phase 2's rule (entity, attribute, value or scope).

    python3 scripts/pipeline_explore.py [--json results/pipeline_fix/exploratory.json]

It reads the run folders in runs/ (not in git), never calls a model, and prints Markdown tables.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.freshness_report import names_city, shown_records  # noqa: E402
from memory_canvas.metrics import latest_results  # noqa: E402
from memory_canvas.pipeline_report import CONFIGS, can_be_pinned, load_facts  # noqa: E402
from memory_canvas.retention_suite import ACTION_PHASES, SCENARIOS  # noqa: E402
from pipeline_tables import LABEL, STORE_LABEL  # noqa: E402
from trust_curve_tables import table  # noqa: E402

DATA = ROOT / 'data/pipeline_fix/test.jsonl'
RUNS = ROOT / 'runs/pipeline_fix/test-r1'
PLANS = ('cancelled', 'overlapping')


def name(config):
    return LABEL[config].replace('**', '') + (', 2,400 bytes' if config.startswith('store2400') else '')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--json', type=Path)
    args = parser.parse_args()
    histories = load_histories(DATA)
    found = {'during': {}, 'stale': {}, 'historical': {}, 'old_plan': {}}
    for config in CONFIGS:
        rows = {r['question_id']: r for r in latest_results(RUNS / config / 'results.jsonl')}
        during, stale = defaultdict(Counter), defaultdict(Counter)
        historical, old_plan = Counter(), {s: Counter() for s in PLANS}
        for history in histories:
            by = {q.category: q for q in history.questions}
            during[history.source]['probes'] += 1
            during[history.source]['right'] += rows[by['during'].id]['score'] == 1
            for phase in ACTION_PHASES:
                called = rows[by[phase].id]['stale_action']
                if called is not None:
                    stale[f'{history.source}, {phase}']['probes'] += 1
                    stale[f'{history.source}, {phase}']['stale'] += called
            question = by['historical']
            shown = any(names_city(record, question.answers[0]) for record in shown_records(rows[question.id]))
            right = rows[question.id]['score'] == 1
            historical['shown' if shown else 'not shown', 'right' if right else 'wrong'] += 1
            if history.source in PLANS:
                # In these two scenarios, the historical question's answer is the original city.
                ask, city, counts = by['during'], question.answers[0], old_plan[history.source]
                counts['timelines'] += 1
                counts['still in force'] += can_be_pinned(load_facts(RUNS / config, history)[0], ask, city)
                counts['shown'] += any(names_city(r, city) and r['valid_from'] and r['valid_to']
                                       and r['valid_from'] <= ask.date < r['valid_to']
                                       for r in shown_records(rows[ask.id]))
                counts['searched'] += rows[ask.id]['prediction'] == f'search_restaurants: {city}'
        found['during'][config] = {s: dict(during[s]) for s in SCENARIOS}
        found['stale'][config] = {key: dict(counts) for key, counts in sorted(stale.items())}
        found['historical'][config] = {key: {'right': historical[key, 'right'],
                                             'probes': historical[key, 'right'] + historical[key, 'wrong']}
                                       for key in ('shown', 'not shown')}
        found['old_plan'][config] = {s: dict(counts) for s, counts in old_plan.items()}

    def share(counts, key):
        return f"{counts[key]}/{counts['probes']}"

    shown_in_tables = ('r0_e0', 'r1_e1', 'k32_e0', 'store2400_r0_e0', 'store2400_r0_e1')
    print('### During-trip accuracy by scenario\n')
    print(table(['Scenario', *map(name, shown_in_tables)],
                [[s.replace('_', ' '), *[share(found['during'][c][s], 'right') for c in shown_in_tables]]
                 for s in SCENARIOS]))
    print('\n### Stale calls by scenario and phase (only where any setup in this table made one)\n')
    keys = [key for key in found['stale']['r0_e0'] if any(found['stale'][c][key]['stale'] for c in shown_in_tables)]
    print(table(['Scenario and phase', *map(name, shown_in_tables)],
                [[key.replace('_', ' '), *[share(found['stale'][c][key], 'stale') for c in shown_in_tables]]
                 for key in keys]))
    print('\n### Historical recall: was the right city shown?\n')
    print(table(['Store', 'Config', 'Right city shown', 'Right when shown', 'Right when not shown'],
                [[STORE_LABEL[c], LABEL[c], f"{h['shown']['probes']}/{len(histories)}", share(h['shown'], 'right'),
                  share(h['not shown'], 'right')] for c, h in found['historical'].items()]))
    print('\n### Cancelled and overlapping plans: the old dated record, on the during-trip question\n')
    rows = [[s, STORE_LABEL[c], LABEL[c], *[f"{found['old_plan'][c][s].get(key, 0)}/{found['old_plan'][c][s]['timelines']}"
                                            for key in ('still in force', 'shown', 'searched')]]
            for s in PLANS for c in CONFIGS]
    print(table(['Scenario', 'Store', 'Config', 'C2 would still show a dated record of the original city, covering that day',
                 'One was shown', 'Searched the original city'], rows))
    if args.json:
        args.json.write_text(json.dumps(found, indent=1) + '\n')


if __name__ == '__main__':
    main()
