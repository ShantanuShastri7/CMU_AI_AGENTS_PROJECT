"""Recount the main test numbers from the raw answers, without using memory_canvas.freshness_report.

Uses only the frozen data file and each run's results.jsonl (replicate 0). It compares every
count, difference, discordant pair and McNemar p-value with the committed summaries, and fails
if any differ. Needs the run folders in runs/ (not in git).

    python3 scripts/recount_test.py
"""
import json
from math import comb
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
STALE, ASK = ('short_stay', 'past_mention'), 'clarify_location'


def same(left, right):
    return ' '.join(left.casefold().split()) == ' '.join(right.casefold().split())


def load_probes():
    probes = {}
    for line in (ROOT / 'data/freshness/test.jsonl').read_text().split('\n'):
        if line.strip():
            story = json.loads(line)
            family, replica = story['source'].rsplit('-', 1)
            for q in story['questions']:
                if q['category'] in ('soon', 'later'):
                    probes[q['id']] = (family, replica, q['category'], q['answers'], q['stale_answers'])
    return probes


def units(probes, folder, condition):
    """metric -> {unit: True/False}, as defined in RESULTS.md."""
    answers = {}
    for line in (ROOT / f'runs/freshness/test-r1/{folder}/results.jsonl').read_text().split('\n'):
        if line.strip():
            row = json.loads(line)
            if row['condition'] == condition and row['replicate'] == 0:
                answers[row['question_id']] = row['prediction']
    out, pairs = {'stale_call': {}, 'over_asking': {}, 'soon': {}}, {}
    for qid, (family, replica, category, gold, stale) in probes.items():
        answer = answers[qid]
        right = any(same(answer, g) for g in gold)
        if category == 'soon':
            out['soon'][qid] = right
            continue
        if family in STALE:
            out['stale_call'][qid] = any(same(answer, s) for s in stale)
        else:
            out['over_asking'][qid] = answer == ASK
        if family in ('short_stay', 'long_stay'):
            pairs.setdefault(replica, []).append(right)
    return {**out, 'matched_pair': {r: len(v) == 2 and all(v) for r, v in pairs.items()}}


def mcnemar(left_only, right_only):
    n = left_only + right_only
    return 1.0 if not n else min(1.0, 2 * sum(comb(n, i) for i in range(min(left_only, right_only) + 1)) / 2 ** n)


def main():
    probes, checked, wrong = load_probes(), 0, []
    for name in ('open_ended', 'top32'):
        summary = json.loads((ROOT / f'results/freshness/test_r1_{name}_summary.json').read_text())
        counts = {(condition, variant): units(probes, f'{name}-{variant}', condition)
                  for condition, variants in summary['conditions'].items() for variant in variants}
        for (condition, variant), metrics in counts.items():
            for metric, values in metrics.items():
                reported = summary['conditions'][condition][variant]['metrics'][metric]
                checked += 1
                if (sum(values.values()), len(values)) != (reported['k'], reported['n']):
                    wrong.append((name, condition, variant, metric))
        for c in summary['comparisons']:
            a, b = (counts[c['condition'], v][c['metric']] for v in (c['variant'], 'baseline'))
            left, right = sum(a[u] and not b[u] for u in a), sum(b[u] and not a[u] for u in a)
            difference = (sum(a.values()) - sum(b.values())) / len(a)
            checked += 1
            if ((left, right) != (c['discordant_left_only'], c['discordant_right_only'])
                    or abs(difference - c['mean_difference']) > 1e-12
                    or abs(mcnemar(left, right) - c['mcnemar_exact_p']) > 1e-12):
                wrong.append((name, c['condition'], c['variant'], c['metric'], 'comparison'))
    print(f'{checked} counts and comparisons checked, {len(wrong)} differ' + ''.join(f'\n  {w}' for w in wrong))
    return bool(wrong)


if __name__ == '__main__':
    sys.exit(main())
