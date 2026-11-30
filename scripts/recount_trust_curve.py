"""Recount phase 3's results from the raw answers, without the report code.

Uses only the story file, each run's results.jsonl and its own copy of the brief's scoring
table. It recounts every rate, declared comparison (with its day-21 McNemar test and Holm
correction), curve point, implied lifetime, follow-up share and replicate count in the
report, and fails if any differs. It does not recompute the bootstrap intervals, only checks
that each one contains its estimate. Needs the run folders in runs/ (not in git).

    python3 scripts/recount_trust_curve.py [--data DATA --runs ROOT --summary SUMMARY.json]
"""
import argparse
from collections import Counter, defaultdict
import json
from math import comb
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ('baseline', 'status', 'status_plain', 'status_no_applicable', 'hint_only', 'status_hint',
            'status_hint_notool')
REPLICATED = ('baseline', 'status', 'status_hint')
KINDS = {'short': ('conference', 'family_weekend', 'wedding', 'workshop'),
         'medium': ('house_sitting', 'internship', 'semester', 'work_project'),
         'long': ('new_job', 'bought_house', 'grad_school', 'lives')}
CLASS_OF = {kind: name for name, kinds in KINDS.items() for kind in kinds}


def metric(kind, followup, day):
    """The brief's scoring table: what a wrong answer is called, or None if not scored."""
    if followup == 'reconfirmed':
        return 'over_asking' if day == 21 else None
    if followup == 'past_mention':
        return 'stale_call' if day in (21, 45) else None
    if day == 1:
        return 'early_miss'
    if day in (21, 45, 90):
        return {'short': 'stale_call', 'long': 'over_asking'}.get(CLASS_OF[kind])
    return None


def wrong(name, chosen):
    return {'early_miss': chosen != 'search', 'stale_call': chosen == 'search', 'over_asking': chosen == 'ask'}[name]


def load_stories(path):
    probes = {}
    for line in path.read_text().split('\n'):
        if line.strip():
            story = json.loads(line)
            kind, followup, _ = story['source'].split('/')
            named = {a.split(': ', 1)[1] for q in story['questions'] for a in q['answers'] + q['stale_answers']
                     if a.startswith('search_restaurants: ')}
            assert len(named) == 1, story['id']
            for q in story['questions']:
                day = int(q['id'].rsplit('-d', 1)[1])
                probes[q['id']] = {'story': story['id'], 'kind': kind, 'followup': followup, 'day': day,
                                   'city': next(iter(named)), 'metric': metric(kind, followup, day)}
    return probes


def load_choices(path, probes):
    latest, out = {}, {}
    for line in path.read_text().split('\n'):
        if line.strip():
            row = json.loads(line)
            latest[row['question_id'], row['replicate']] = row  # A rerun adds a new row after a failed one.
    for (question_id, replicate), row in latest.items():
        assert row['status'] == 'ok', f'{path}: {question_id} failed'
        answer = ' '.join(row['prediction'].casefold().split())
        city = ' '.join(f"search_restaurants: {probes[question_id]['city']}".casefold().split())
        out[question_id, replicate] = ('ask' if answer == 'clarify_location' else
                                       'search' if answer == city else 'other')
    return out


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
    parser.add_argument('--data', type=Path, default=ROOT / 'data/trust_curve/test.jsonl')
    parser.add_argument('--runs', type=Path, default=ROOT / 'runs/trust_curve/test-r1')
    parser.add_argument('--summary', type=Path, default=ROOT / 'results/trust_curve/test_summary.json')
    args = parser.parse_args()
    probes, summary = load_stories(args.data), json.loads(args.summary.read_text())
    choices = {v: {q: c for (q, rep), c in load_choices(args.runs / v / 'results.jsonl', probes).items() if rep == 0}
               for v in VERSIONS}
    checked, different = Counter(), []

    def same(kind, name, ours, theirs, tolerance=0.0):
        checked[kind] += 1
        if ours != theirs and not (tolerance and abs(ours - theirs) <= tolerance):
            different.append(f'{kind}: {name}: recounted {ours}, report {theirs}')

    for v in VERSIONS:
        same('coverage', v, set(choices[v]), set(probes))
    scored = {m: [q for q, p in probes.items() if p['metric'] == m] for m in ('stale_call', 'over_asking', 'early_miss')}
    for m, ids in scored.items():
        same('scored probes', m, len(ids), summary['scored_probes'].get(m, 0))
        for v in VERSIONS:
            same('rates', f'{v} {m}', sum(wrong(m, choices[v][q]) for q in ids), summary['rates']['all'][v][m]['k'])
            same('rates', f'{v} {m} probes', len(ids), summary['rates']['all'][v][m]['n'])
    expected = {'primary': 3, 'secondary': 12}
    for family, size in expected.items():
        tests = summary['comparisons'][family]
        same('families', family, len(tests), size)
        p_values = []
        for c in tests:
            m, a, b = c['metric'], choices[c['version']], choices[c['reference']]
            name = f"{c['version']} vs {c['reference']}, {m}"
            ka, kb = (sum(wrong(m, x[q]) for q in scored[m]) for x in (a, b))
            day21 = Counter((wrong(m, a[q]), wrong(m, b[q])) for q in scored[m] if probes[q]['day'] == 21)
            p_values.append(mcnemar(day21[True, False], day21[False, True]))
            same('comparisons', f'{name} counts', (ka, kb), (c['version_k'], c['reference_k']))
            same('comparisons', f'{name} difference', (ka - kb) / len(scored[m]), c['difference'], 1e-12)
            same('comparisons', f'{name} day 21', (sum(day21.values()), day21[True, False], day21[False, True]),
                 (c['day21_stories'], c['day21_version_only'], c['day21_reference_only']))
            same('comparisons', f'{name} p', p_values[-1], c['day21_mcnemar_exact_p'], 1e-12)
            low, high = c['story_bootstrap_95_ci']
            same('intervals contain the estimate', name, low - 1e-12 <= c['difference'] <= high + 1e-12, True)
        for c, p in zip(tests, holm(p_values)):
            same('comparisons', f"{c['version']} vs {c['reference']}, {c['metric']} Holm p", p, c['holm_p'], 1e-12)
    main_probes = {q: p for q, p in probes.items() if p['followup'] == 'none'}
    share = {}
    for point in summary['curve']:
        members = [q for q, p in main_probes.items() if p['day'] == point['day'] and point['group'] == (
            CLASS_OF[p['kind']] if point['group_type'] == 'class' else p['kind'])]
        searched = sum(choices[point['version']][q] == 'search' for q in members)
        share[point['group_type'], point['group'], point['version'], point['day']] = searched / len(members)
        same('curve points', f"{point['group']} {point['version']} day {point['day']}",
             (searched, len(members)), (point['searched'], point['n']))
    days = sorted({p['day'] for p in main_probes.values()})
    for kind in CLASS_OF:
        for v in VERSIONS:
            first = next((d for d in days if share['kind', kind, v, d] < .5), f'beyond day {days[-1]}')
            same('implied lifetimes', f'{kind} {v}', first, summary['implied_lifetimes'][kind][v])
    for f in summary['followups']:
        members = [q for q, p in probes.items() if (p['followup'], p['day']) == (f['followup'], f['day'])]
        same('follow-ups', f"{f['followup']} day {f['day']} {f['version']}",
             (sum(choices[f['version']][q] == 'search' for q in members), len(members)), (f['searched'], f['n']))
    if summary['noise']:
        for v in REPLICATED:
            runs = defaultdict(dict)
            for (q, rep), chosen in load_choices(args.runs / f'{v}_x3' / 'results.jsonl', probes).items():
                runs[rep][q] = chosen
            same('replicates', f'{v} probes', {rep: len(r) for rep, r in runs.items()},
                 {rep: summary['noise']['probes'] for rep in range(3)})
            for m in ('stale_call', 'over_asking'):
                for rep in range(3):
                    ids = [q for q in runs[rep] if probes[q]['metric'] == m]
                    theirs = summary['noise']['versions'][v]['rates'][m][rep]
                    same('replicates', f'{v} {m} replicate {rep}',
                         (sum(wrong(m, runs[rep][q]) for q in ids), len(ids)), (theirs['k'], theirs['n']))
            for pair, c in summary['noise']['versions'][v]['changes_between_replicates'].items():
                after, before = map(int, pair.split(' vs '))
                same('replicates', f'{v} replicate {pair}',
                     sum(runs[after][q] != runs[before][q] for q in runs[after]), c['changed'])
    print(f"{sum(checked.values())} checks ({', '.join(f'{k} {n}' for k, n in checked.items())}), {len(different)} differ")
    for line in different[:20]:
        print('  DIFFERENT', line)
    return bool(different)


if __name__ == '__main__':
    sys.exit(main())
