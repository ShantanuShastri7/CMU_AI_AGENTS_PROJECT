"""Phase 3 report: is the hint's benefit real, which part works, and how trust changes with time.

Scores the trust-curve stories (freshness_suite.build_trust_stories) for all seven versions.
freshness_suite.trust_label() says which probes are scored. A wrong answer is one of:
    early_miss   day 1: did not search the stay's city
    stale_call   the stay is over: searched the stay's city
    over_asking  the stay still holds: asked for the location
A search for another city, or no valid tool call, is none of the last two. It is counted as `other`.

Tables and comparisons use replicate 0. Every interval is a percentile bootstrap that resamples
whole stories (2,000 resamples, seed 42), so a story's probes always stay together. Each declared
comparison also has an exact McNemar test on the day-21 probe only, which every story has at most
once. Holm corrects the three PRIMARY tests and the twelve SECONDARY tests separately. Results
for probes where a shown record names the city, the curve, the implied lifetimes and the
replicate noise are descriptive.

The report stops if a planned answer is missing, if runs differ in more than the version, or if
any record shown differs from baseline's by more than that version's permitted change.

    python3 -m memory_canvas.trust_curve_report --data DATA --name test --output-dir DIR \\
        --run baseline=RUN_DIR --run status=RUN_DIR ... --replicates baseline=RUN_DIR ...
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
import random
from statistics import mean

from .data import load_histories, select
from .freshness_report import names_city, shown_records
from .freshness_suite import FOLLOWUP_TYPES, NO_FOLLOWUP, probe_day, stay_city, trust_label, trust_story
from .metrics import latest_results
from .reader import ACTION_METRIC
from .stats import holm, mcnemar_exact
from .stay_phrases import KINDS
from .types import History, canonical, digest
from .variants import ACTION_VARIANTS, action_records

RESAMPLES, SEED = 2000, 42
MCNEMAR_DAY = 21
CLASSES = ('short', 'medium', 'long')
METRICS = ('stale_call', 'over_asking', 'early_miss')
PRIMARY = (('status_hint', 'baseline', 'stale_call'), ('status_hint', 'baseline', 'over_asking'),
           ('status', 'baseline', 'stale_call'))
SECONDARY = tuple((version, 'baseline', metric)
                  for version in ('status_plain', 'status_no_applicable', 'hint_only', 'status_hint_notool')
                  for metric in ('stale_call', 'over_asking')) + (
    ('status_plain', 'status', 'stale_call'), ('status_no_applicable', 'status', 'stale_call'),
    ('hint_only', 'status_hint', 'stale_call'), ('status_hint_notool', 'status_hint', 'stale_call'))
REPLICATED = ('baseline', 'status', 'status_hint')
BEYOND = 'beyond day {}'  # filled with the last day probed


@dataclass(frozen=True)
class Probe:
    id: str
    story: str
    kind: str
    stay_class: str
    followup: str
    day: int
    city: str
    metric: str | None  # what a wrong answer is called; None if the probe is not scored


def probes_of(histories: list[History]) -> list[Probe]:
    out = []
    for history in histories:
        kind, followup, _ = trust_story(history)
        city, start = stay_city(history), date.fromisoformat(history.sessions[0].observed_at[:10])
        for question in history.questions:
            day = probe_day(question)  # The days come from the data, so a shorter design needs no change here.
            if question.metric != ACTION_METRIC or (date.fromisoformat(question.date[:10]) - start).days != day:
                raise ValueError(f'{question.id} is not a trust-curve probe {day} days after its story starts')
            label = trust_label(kind, followup, day)
            out.append(Probe(question.id, history.id, kind, KINDS[kind]['class'], followup, day, city,
                             label[1] if label else None))
    return out


def choice(prediction: str, city: str) -> str:
    if prediction == 'clarify_location':
        return 'ask'
    return 'search' if canonical(prediction) == canonical(f'search_restaurants: {city}') else 'other'


def is_wrong(metric: str, chosen: str) -> bool:
    return {'early_miss': chosen != 'search', 'stale_call': chosen == 'search', 'over_asking': chosen == 'ask'}[metric]


# ------------------------------------------------------------------------------ intervals
def percentiles(estimates: list[float]) -> list[float]:
    estimates.sort()
    return [estimates[int(.025 * len(estimates))], estimates[min(len(estimates) - 1, int(.975 * len(estimates)))]]


def bootstrap_ratio(stories: dict[str, tuple[int, int]]) -> list[float] | None:
    """Interval for sum(numerators) / sum(denominators), resampling whole stories."""
    clusters = [stories[key] for key in sorted(stories) if stories[key][1]]
    if not clusters:
        return None
    rng, estimates = random.Random(SEED), []
    for _ in range(RESAMPLES):
        drawn = rng.choices(clusters, k=len(clusters))
        estimates.append(sum(n for n, _ in drawn) / sum(d for _, d in drawn))
    return percentiles(estimates)


def bootstrap_columns(rows: list[list[int]]) -> list[list[float]]:
    """Intervals for the mean of each column of 0/1 rows, resampling whole rows (one per story).

    Each row is packed into one integer, 20 bits per column, so one sum adds every column.
    """
    if len(rows) >= 1 << 20:
        raise ValueError('Too many stories for packed sums')
    packed = [sum(value << 20 * i for i, value in enumerate(row)) for row in rows]
    rng, columns = random.Random(SEED), [[] for _ in rows[0]]
    for _ in range(RESAMPLES):
        total = sum(rng.choices(packed, k=len(packed)))
        for i, column in enumerate(columns):
            column.append((total >> 20 * i & (1 << 20) - 1) / len(packed))
    return [percentiles(column) for column in columns]


# ------------------------------------------------------------------------------ loading
def load_run(run_dir: Path, version: str, histories: list[History], replicates: int = 1) -> tuple[dict, dict]:
    """Rows keyed by (question id, replicate), after checking that the run is complete."""
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    exp = manifest['config']['experiment']
    chosen = manifest['selected_question_ids']
    if manifest['dataset_sha256'] != digest([h.to_dict() for h in select(histories, ids=set(chosen))]):
        raise ValueError(f'{run_dir} was run on a different dataset')
    if exp.get('reader_variant', 'baseline') != version or int(exp.get('replicates', 1)) != replicates:
        raise ValueError(f'{run_dir} is not a {version} run with {replicates} replicate(s)')
    if exp['conditions'] != ['C2']:
        raise ValueError(f'{run_dir} must run full-archive C2 only')
    rows = {(r['question_id'], r.get('replicate', 0)): r for r in latest_results(run_dir / 'results.jsonl')}
    planned = {(q, rep) for q in chosen for rep in range(replicates)}
    bad = [key for key in planned if key not in rows or rows[key]['status'] != 'ok']
    if bad:
        raise ValueError(f'{run_dir}: {len(bad)} of {len(planned)} planned answers missing or failed, e.g. {min(bad)}')
    return {key: rows[key] for key in planned}, manifest


def check_same_setup(manifests: dict[str, dict]) -> None:
    def setup(manifest):
        exp = {k: v for k, v in manifest['config']['experiment'].items() if k not in ('reader_variant', 'replicates')}
        return exp, manifest['config']['models'], manifest['models'], manifest['code_sha256']

    first = setup(manifests['baseline'])
    for name, manifest in manifests.items():
        if setup(manifest) != first:
            raise ValueError(f'{name} differs from baseline in more than the version')


def check_records(probes: list[Probe], dates: dict[str, str], baseline: dict[str, dict], version: str,
                  answers: dict[str, dict]) -> int:
    """Same record ids, in the same order, and no change to their text beyond the permitted one."""
    for probe in probes:
        ours, base = answers[probe.id], baseline[probe.id]
        ids = base['memory'][0]['retained_ids']
        if ours['memory'][0]['retained_ids'] != ids:
            raise ValueError(f'{probe.id}: {version} was shown different records than baseline')
        if ours['retrieved_contexts'][0] != action_records(base['retrieved_contexts'][0], dates[probe.id], ids, version):
            raise ValueError(f'{probe.id}: {version} changed the records by more than its permitted change')
    return len(probes)


# ------------------------------------------------------------------------------ results
def rate(probes: list[Probe], choices: dict[str, str], metric: str) -> dict:
    stories = defaultdict(lambda: [0, 0])
    for p in probes:
        if p.metric == metric:
            stories[p.story][0] += is_wrong(metric, choices[p.id])
            stories[p.story][1] += 1
    k, n = (sum(v[i] for v in stories.values()) for i in (0, 1))
    return {'k': k, 'n': n, 'stories': len(stories), 'rate': k / n if n else None,
            'story_bootstrap_95_ci': bootstrap_ratio({s: tuple(v) for s, v in stories.items()})}


def compare(probes: list[Probe], choices: dict[str, dict[str, str]], version: str, reference: str, metric: str) -> dict:
    """Paired difference over all scored probes, and exact McNemar on the day-21 probe only."""
    stories, left, right, n, day21 = defaultdict(lambda: [0, 0]), 0, 0, 0, Counter()
    for p in probes:
        if p.metric != metric:
            continue
        a, b = (is_wrong(metric, choices[v][p.id]) for v in (version, reference))
        stories[p.story][0] += a - b
        stories[p.story][1] += 1
        left, right, n = left + a, right + b, n + 1
        if p.day == MCNEMAR_DAY:
            day21[a, b] += 1
    version_only, reference_only = day21[True, False], day21[False, True]
    return {'version': version, 'reference': reference, 'metric': metric, 'probes': n, 'stories': len(stories),
            'version_k': left, 'reference_k': right, 'version_rate': left / n if n else None,
            'reference_rate': right / n if n else None, 'difference': (left - right) / n if n else None,
            'story_bootstrap_95_ci': bootstrap_ratio({s: tuple(v) for s, v in stories.items()}),
            'day21_stories': sum(day21.values()), 'day21_version_only': version_only,
            'day21_reference_only': reference_only,
            'day21_mcnemar_exact_p': mcnemar_exact(version_only, reference_only)}


def family(probes, choices, tests, correct=True) -> list[dict]:
    out = [compare(probes, choices, *test) for test in tests]
    if correct:
        adjusted = holm({str(i): c['day21_mcnemar_exact_p'] for i, c in enumerate(out)})
        for i, comparison in enumerate(out):
            comparison['holm_p'] = adjusted[str(i)]
    return out


def breakdown(probes: list[Probe], choices: dict[str, str]) -> list[dict]:
    """Scored rates by group and day: short stays, each follow-up type, long stays, and day 1 by class."""
    groups = defaultdict(list)
    for p in probes:
        if p.metric:
            name = p.followup if p.followup != NO_FOLLOWUP else f'{p.stay_class}, no follow-up'
            groups[p.metric, name, p.day].append(p)
    return [{'metric': metric, 'group': name, 'day': day, **rate(group, choices, metric)}
            for (metric, name, day), group in sorted(groups.items())]


def curve(probes: list[Probe], choices: dict[str, dict[str, str]]) -> list[dict]:
    """Share of main-grid probes that searched the stay's city, by day, for each class and kind."""
    main = [p for p in probes if p.followup == NO_FOLLOWUP]
    days_by_story = defaultdict(set)
    for p in main:
        days_by_story[p.story].add(p.day)
    if len(set(map(frozenset, days_by_story.values()))) != 1:
        raise ValueError('Main stories must all be probed on the same days')
    all_days = sorted(next(iter(days_by_story.values())))
    groups = [('class', c, [p for p in main if p.stay_class == c]) for c in CLASSES]
    groups += [('kind', k, [p for p in main if p.kind == k]) for k in KINDS]
    out = []
    for group_type, name, members in groups:
        stories = defaultdict(dict)
        for p in members:
            stories[p.story][p.day] = p.id
        ordered = [stories[s] for s in sorted(stories)]
        for version in choices:
            rows = [[int(choices[version][days[d]] == 'search') for d in all_days] for days in ordered]
            for i, (day, (low, high)) in enumerate(zip(all_days, bootstrap_columns(rows), strict=True)):
                searched = sum(row[i] for row in rows)
                out.append({'group_type': group_type, 'group': name, 'version': version, 'day': day,
                            'searched': searched, 'n': len(rows), 'share': searched / len(rows), 'low': low, 'high': high})
    return out


def implied_lifetimes(points: list[dict]) -> dict[str, dict[str, int | str]]:
    """Per kind and version, the first day on which fewer than half of the probes search the city."""
    out = {kind: {} for kind in KINDS}
    never = BEYOND.format(max(point['day'] for point in points))
    for point in points:
        if point['group_type'] == 'kind' and point['share'] < .5:
            out[point['group']].setdefault(point['version'], point['day'])
    return {kind: {v: found.get(v, never) for v in ACTION_VARIANTS} for kind, found in out.items()}


def followup_shares(probes: list[Probe], choices: dict[str, dict[str, str]]) -> list[dict]:
    out = []
    for followup in FOLLOWUP_TYPES:
        for day in sorted({p.day for p in probes if p.followup == followup}):
            group = [p for p in probes if (p.followup, p.day) == (followup, day)]
            for version in choices:
                searched = [choices[version][p.id] == 'search' for p in group]
                low, high = bootstrap_columns([[int(s)] for s in searched])[0]
                out.append({'followup': followup, 'day': day, 'version': version, 'searched': sum(searched),
                            'n': len(group), 'share': mean(searched), 'low': low, 'high': high})
    return out


def changed(probes: list[Probe], a: dict[str, str], b: dict[str, str]) -> dict:
    moves = Counter(f'{b[p.id]} -> {a[p.id]}' for p in probes if a[p.id] != b[p.id])
    return {'changed': sum(moves.values()), 'of': len(probes), 'by_direction': dict(sorted(moves.items()))}


def noise(probes: list[Probe], replicate_rows: dict[str, dict], choices: dict[str, dict[str, str]]) -> dict:
    """Run-to-run changes on the random quarter of stories that was run three times."""
    by_id = {p.id: p for p in probes}
    subset_ids = {q for rows in replicate_rows.values() for q, _ in rows}
    subset = [by_id[q] for q in sorted(subset_ids)]
    out = {'stories': len({p.story for p in subset}), 'probes': len(subset), 'versions': {}}
    for version, rows in replicate_rows.items():
        runs = {rep: {p.id: choice(rows[p.id, rep]['prediction'], p.city) for p in subset}
                for rep in range(1 + max(rep for _, rep in rows))}
        if runs[0] != {p.id: choices[version][p.id] for p in subset}:
            raise ValueError(f'{version}: replicate 0 differs from the main run')
        out['versions'][version] = {
            'rates': {metric: [rate(subset, run, metric) for run in runs.values()] for metric in METRICS},
            'changes_between_replicates': {f'{b} vs {a}': changed(subset, runs[b], runs[a])
                                           for a in runs for b in runs if a < b}}
    for version in set(choices) - {'baseline'}:
        out.setdefault('changes_from_baseline_replicate_0', {})[version] = changed(
            subset, choices[version], choices['baseline'])
    return out


def diagnostics(probes: list[Probe], rows: dict[str, dict], choices: dict[str, str]) -> dict:
    usage = [rows[p.id]['reader_usage'] for p in probes]
    return {'answers': len(probes), 'choices': dict(sorted(Counter(choices[p.id] for p in probes).items())),
            'no_valid_tool_call': sum(rows[p.id]['prediction'] == '' for p in probes),
            'replies_never_completed': sum(bool(rows[p.id]['truncated']) for p in probes),
            'replies_retried_after_cutoff': sum(u['calls'] > 1 for u in usage),
            'mean_prompt_tokens': mean(u['input_tokens'] / u['calls'] for u in usage),
            'mean_output_tokens_with_retries': mean(u['output_tokens'] for u in usage),
            'records_dropped_by_token_budget': sum(rows[p.id]['memory'][0]['dropped_records'] for p in probes)}


def build(histories: list[History], runs: dict[str, Path], replicate_runs: dict[str, Path] | None = None) -> dict:
    if set(runs) != set(ACTION_VARIANTS):
        raise ValueError('Give one run for each of: ' + ', '.join(ACTION_VARIANTS))
    if set(replicate_runs or {}) - set(REPLICATED):
        raise ValueError('Replicates are for: ' + ', '.join(REPLICATED))
    probes = probes_of(histories)
    dates = {q.id: q.date for h in histories for q in h.questions}
    rows, manifests, compared = {}, {}, 0
    for version in ACTION_VARIANTS:  # baseline is first
        answers, manifests[version] = load_run(runs[version], version, histories)
        rows[version] = {q: row for (q, _), row in answers.items()}
        if set(rows[version]) != set(dates):
            raise ValueError(f'{version} does not cover every probe')
        compared += check_records(probes, dates, rows['baseline'], version, rows[version])
        if version != 'baseline':
            # Checked above. Only baseline's records are used below, and keeping every version's
            # would hold the text of tens of thousands of answers in memory at once.
            for row in rows[version].values():
                del row['retrieved_contexts']
    checks = {'answers_compared_with_baseline': compared, 'different_record_ids': 0,
              'changes_beyond_the_permitted_one': 0}
    repeated = {}
    for version, path in (replicate_runs or {}).items():
        answers, manifests[f'{version} (replicates)'] = load_run(path, version, histories, 3)
        repeated[version] = {key: {'prediction': row['prediction']} for key, row in answers.items()}
    if len({frozenset(q for q, _ in answers) for answers in repeated.values()}) > 1:
        raise ValueError('The replicate runs cover different probes')
    check_same_setup(manifests)
    choices = {v: {p.id: choice(rows[v][p.id]['prediction'], p.city) for p in probes} for v in rows}
    # The records shown are the same in every version, so this does not depend on any answer.
    shown = [p for p in probes if any(names_city(r, p.city) for r in shown_records(rows['baseline'][p.id]))]
    shown_ids = {p.id for p in shown}
    points = curve(probes, choices)
    manifest = manifests['baseline']
    return {
        'dataset_sha256': digest([h.to_dict() for h in histories]), 'stories': len(histories), 'probes': len(probes),
        'scored_probes': dict(Counter(p.metric for p in probes if p.metric)),
        'models': {k: manifest['models'][k] for k in ('reader', 'extractor')}, 'code_sha256': manifest['code_sha256'],
        'intervals': f'percentile bootstrap over whole stories, {RESAMPLES} resamples, seed {SEED}',
        'checks': checks,
        'visibility': {
            'probes_where_a_shown_record_names_the_city': len(shown), 'probes': len(probes),
            'share_not_shown': 1 - len(shown) / len(probes),
            'not_shown_by_kind_and_day': {f'{kind}/{followup}/day {day}': n for (kind, followup, day), n in sorted(
                Counter((p.kind, p.followup, p.day) for p in probes if p.id not in shown_ids).items())}},
        'diagnostics': {v: diagnostics(probes, rows[v], choices[v]) for v in rows},
        'rates': {subset: {v: {m: rate(members, choices[v], m) for m in METRICS} for v in choices}
                  for subset, members in (('all', probes), ('city shown', shown))},
        'breakdown': {v: breakdown(probes, choices[v]) for v in choices},
        'comparisons': {'primary': family(probes, choices, PRIMARY), 'secondary': family(probes, choices, SECONDARY),
                        # Descriptive: no correction, and not part of either declared family.
                        'city_shown_only': family(shown, choices, PRIMARY + SECONDARY, correct=False)},
        'curve': points, 'implied_lifetimes': implied_lifetimes(points),
        'followups': followup_shares(probes, choices),
        'noise': noise(probes, repeated, choices) if repeated else None,
    }


# ------------------------------------------------------------------------------ output
def write_csv(path: Path, rows: list[dict]) -> None:
    flat = []
    for row in rows:
        row = dict(row)
        interval = row.pop('story_bootstrap_95_ci', None)
        if 'low' not in row:
            row['low'], row['high'] = interval or ('', '')
        flat.append(row)
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(flat[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(flat)


def write(result: dict, output_dir: Path, name: str) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / f'{name}_summary.json').write_text(json.dumps(result, indent=1) + '\n')
    write_csv(output_dir / f'{name}_curve.csv', result['curve'])
    write_csv(output_dir / f'{name}_comparisons.csv', [
        {'family': name_, **{'holm_p': '', **c}} for name_, tests in result['comparisons'].items() for c in tests])
    write_csv(output_dir / f'{name}_rates.csv', [
        {'probes_used': subset, 'version': version, 'metric': metric, **r}
        for subset, versions in result['rates'].items() for version, metrics in versions.items()
        for metric, r in metrics.items()])


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data', required=True)
    parser.add_argument('--run', action='append', required=True, metavar='VERSION=RUN_DIR')
    parser.add_argument('--replicates', action='append', default=[], metavar='VERSION=RUN_DIR',
                        help='The three-replicate runs on the random quarter of stories')
    parser.add_argument('--name', required=True, help='File name prefix, e.g. test')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)

    def pairs(items):
        out = {}
        for item in items:
            version, _, path = item.partition('=')
            if not path or version in out:
                parser.error(f'Expected one VERSION=RUN_DIR per version, got {item}')
            out[version] = Path(path)
        return out

    result = build(load_histories(args.data), pairs(args.run), pairs(args.replicates))
    write(result, args.output_dir, args.name)
    visible = result['visibility']
    print(f"stories {result['stories']}, probes {result['probes']}, city not shown {visible['share_not_shown']:.1%}")
    for version, metrics in result['rates']['all'].items():
        d = result['diagnostics'][version]
        print(f'{version:21s}', ' '.join(f"{m}={r['k']}/{r['n']}" for m, r in metrics.items()),
              f"other={d['choices'].get('other', 0)} never_completed={d['replies_never_completed']} "
              f"retried={d['replies_retried_after_cutoff']}")


if __name__ == '__main__':
    main()
