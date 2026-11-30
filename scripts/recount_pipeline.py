"""Recount phase 4's results from the raw answers, without the report code.

Uses only the story file, each run's results.jsonl and its own copy of the rules. It scores
every answer again, then recounts every rate, declared comparison (with its McNemar test and Holm
correction), city-shown count, replicate rate and the number of errors in the cause breakdown. It
fails if anything differs. It does not recompute the bootstrap intervals, only checks that
each one contains its estimate. It also does not recompute how trips were stored or why each error happened.
The report rebuilds those retrievals instead. Needs the run folders in runs/ (not in git).

    python3 scripts/recount_pipeline.py [--data DATA --runs ROOT --summary SUMMARY.json]
"""
import argparse
from collections import Counter
import json
from math import comb
from pathlib import Path
import re
import string
import sys

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ('r0_e0', 'r1_e0', 'r2_e0', 'k32_e0', 'r0_e1', 'r1_e1', 'r2_e1', 'store2400_r0_e0', 'store2400_r0_e1')
REPLICATED = ('r0_e0', 'r1_e1')
PHASES = ('before', 'during', 'after')
TESTS = {'primary': 2, 'secondary': 13}


def same_text(text):
    return ' '.join(text.casefold().split())


def plain_answer(text):
    text = text.lower().translate(str.maketrans('', '', string.punctuation))
    return ' '.join(re.sub(r'\b(a|an|the)\b', ' ', text).split())


def load_timelines(path):
    out = {}
    for line in path.read_text().split('\n'):
        if line.strip():
            story = json.loads(line)
            out[story['id']] = {q['category']: q for q in story['questions']}
    return out


def latest(path):
    rows = {}
    for line in path.read_text().split('\n'):
        if line.strip():
            row = json.loads(line)
            rows[row['question_id'], row.get('replicate', 0)] = row  # a rerun adds a newer row
    return rows


def right(question, row):
    if question['category'] in PHASES:
        return same_text(row['prediction']) in {same_text(a) for a in question['answers']}
    return plain_answer(row['prediction']) in {plain_answer(a) for a in question['answers']}


def stale(question, row):
    """True or False for action probes where a stale call is possible, and None for the rest."""
    if question['category'] not in PHASES or not question['stale_answers']:
        return None
    return same_text(row['prediction']) in {same_text(a) for a in question['stale_answers']}


def score(timeline, rows, replicate=0):
    """{measure: (count, probes)} for one timeline."""
    row = {category: rows[q['id'], replicate] for category, q in timeline.items()}
    assert all(r['status'] == 'ok' for r in row.values())
    correct = {category: right(q, row[category]) for category, q in timeline.items()}
    stale_calls = [s for s in (stale(timeline[p], row[p]) for p in PHASES) if s is not None]
    return {**{p: (int(correct[p]), 1) for p in PHASES}, 'historical': (int(correct['historical']), 1),
            'durable': (int(correct['durable']), 1), 'full_timeline': (int(all(correct[p] for p in PHASES)), 1),
            'action': (sum(correct[p] for p in PHASES), 3), 'stale_call': (sum(stale_calls), len(stale_calls)),
            'clarification': (sum(row[p]['prediction'] == 'clarify_location' for p in PHASES), 3)}


def total(results, measure):
    return tuple(sum(r[measure][i] for r in results.values()) for i in (0, 1))


def words(text):
    return ' ' + ' '.join(re.findall('[a-z0-9]+', (text or '').lower())) + ' '


def city_shown(row, city):
    blocks = row['retrieved_contexts'][0].split('\n\n') if row['retrieved_contexts'][0] else []
    return any(words(city) in words(record.get(field)) for record in map(json.loads, blocks)
               for field in ('entity', 'attribute', 'value', 'scope'))


def mcnemar(a, b):
    n = a + b
    return 1.0 if not n else min(1.0, 2 * sum(comb(n, i) for i in range(min(a, b) + 1)) / 2 ** n)


def holm(values):
    order, out, highest = sorted(range(len(values)), key=lambda i: values[i]), [0] * len(values), 0
    for rank, i in enumerate(order):
        highest = max(highest, min(1.0, (len(values) - rank) * values[i]))
        out[i] = highest
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data', type=Path, default=ROOT / 'data/pipeline_fix/test.jsonl')
    parser.add_argument('--runs', type=Path, default=ROOT / 'runs/pipeline_fix/test-r1')
    parser.add_argument('--summary', type=Path, default=ROOT / 'results/pipeline_fix/test_summary.json')
    args = parser.parse_args()
    summary = json.loads(args.summary.read_text())
    timelines = {t: q for t, q in load_timelines(args.data).items() if t not in summary['excluded_timelines']}
    checked, different = Counter(), []

    def same(kind, name, ours, theirs, tolerance=0.0):
        checked[kind] += 1
        if ours != theirs and not (tolerance and abs(ours - theirs) <= tolerance):
            different.append(f'{kind}: {name}: recounted {ours}, report {theirs}')

    same('coverage', 'timelines', len(timelines), summary['timelines'])
    same('coverage', 'probes', sum(map(len, timelines.values())), summary['probes'])
    rows = {config: latest(args.runs / config / 'results.jsonl') for config in CONFIGS}
    results = {config: {t: score(q, rows[config]) for t, q in timelines.items()} for config in CONFIGS}
    for config in CONFIGS:
        for measure, reported in summary['rates'][config].items():
            same('rates', f'{config} {measure}', total(results[config], measure), (reported['k'], reported['n']))
            low, high = reported['timeline_bootstrap_95_ci']
            same('intervals contain the estimate', f'{config} {measure}',
                 low - 1e-12 <= reported['rate'] <= high + 1e-12, True)
        trips = {t: q['during'] for t, q in timelines.items() if q['during']['answers'][0] != 'clarify_location'}
        shown = {t: city_shown(rows[config][q['id'], 0], q['answers'][0].partition(': ')[2]) for t, q in trips.items()}
        reported = summary['trips'][config]
        same('trips', f'{config} probes', len(trips), reported['probes'])
        same('trips', f'{config} city shown', sum(shown.values()), reported['shown']['k'])
        for key, wanted in (('when_shown', True), ('when_not_shown', False)):
            group = [t for t in trips if shown[t] == wanted]
            same('trips', f'{config} {key}', (sum(results[config][t]['during'][0] for t in group), len(group)),
                 (reported[key]['right'], reported[key]['probes']))
        same('trips', f'{config} stored', sum(s['trips'] for s in reported['stored'].values()), len(trips))
    for family, size in TESTS.items():
        tests = summary['comparisons'][family]
        same('families', family, len(tests), size)
        p_values = []
        for c in tests:
            m, a, b = c['measure'], results[c['version']], results[c['reference']]
            name = f"{c['version']} vs {c['reference']}, {m}"
            (ka, n), (kb, _) = total(a, m), total(b, m)
            pairs = Counter((a[t][m][0] > 0, b[t][m][0] > 0) for t in timelines if a[t][m][1])
            p_values.append(mcnemar(pairs[True, False], pairs[False, True]))
            same('comparisons', f'{name} counts', (ka, kb, n), (c['version_k'], c['reference_k'], c['probes']))
            same('comparisons', f'{name} difference', (ka - kb) / n, c['difference'], 1e-12)
            same('comparisons', f'{name} timelines', (sum(pairs.values()), pairs[True, False], pairs[False, True]),
                 (c['timelines'], c['timelines_version_only'], c['timelines_reference_only']))
            same('comparisons', f'{name} p', p_values[-1], c['mcnemar_exact_p'], 1e-12)
            low, high = c['timeline_bootstrap_95_ci']
            same('intervals contain the estimate', name, low - 1e-12 <= c['difference'] <= high + 1e-12, True)
        for c, p in zip(tests, holm(p_values)):
            same('comparisons', f"{c['version']} vs {c['reference']}, {c['measure']} Holm p", p, c['holm_p'], 1e-12)
    for config, causes in summary['error_causes'].items():
        wrong, calls, both = 0, 0, 0
        for t, q in timelines.items():
            bad = not results[config][t]['during'][0]
            stale_during = bool(stale(q['during'], rows[config][q['during']['id'], 0]))
            wrong += bad
            calls += results[config][t]['stale_call'][0]
            both += bad and stale_during
        same('errors', config, (wrong + calls - both, wrong, calls, both),
             (causes['errors'], causes['wrong_during'], causes['stale_calls'], causes['both']))
        for reading in ('single', 'combined'):
            same('errors', f'{config} {reading} causes add up', sum(causes[reading]['by_step'].values()), causes['errors'])
    if summary['noise']:
        for config in REPLICATED:
            repeated, entry = latest(args.runs / f'{config}_x3' / 'results.jsonl'), summary['noise'][config]
            chosen = {t: q for t, q in timelines.items() if (q['during']['id'], 0) in repeated}
            same('replicates', f'{config} timelines', len(chosen), entry['timelines'])
            for replicate in range(3):
                again = {t: score(q, repeated, replicate) for t, q in chosen.items()}
                for measure, rates in entry['rates'].items():
                    same('replicates', f'{config} {measure} replicate {replicate}', total(again, measure),
                         (rates[replicate]['k'], rates[replicate]['n']))
            for pair, changed in entry['answers_changed_between_replicates'].items():
                after, before = map(int, pair.split(' vs '))
                same('replicates', f'{config} replicate {pair}', sum(
                    same_text(repeated[q['id'], after]['prediction']) != same_text(repeated[q['id'], before]['prediction'])
                    for t in chosen for q in chosen[t].values()), changed)
    print(f"{sum(checked.values())} checks ({', '.join(f'{k} {n}' for k, n in checked.items())}), {len(different)} differ")
    for line in different[:20]:
        print('  DIFFERENT', line)
    return bool(different)


if __name__ == '__main__':
    sys.exit(main())
