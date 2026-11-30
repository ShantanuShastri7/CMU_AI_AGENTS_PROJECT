"""Print the phase 3 tables as Markdown, straight from a *_summary.json file.

    python3 scripts/trust_curve_tables.py results/trust_curve/test_summary.json [--section NAME]

Every table in results/trust_curve/RESULTS.md that describes a run comes from this output.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memory_canvas.stay_phrases import FOLLOWUPS, KINDS  # noqa: E402
from memory_canvas.trust_curve_report import CLASSES  # noqa: E402
from memory_canvas.variants import ACTION_VARIANTS, ACTION_VERSIONS  # noqa: E402

METRIC = {'stale_call': 'Stale calls', 'over_asking': 'Over-asking', 'early_miss': 'Early misses (day 1)'}


def row(cells):
    return '| ' + ' | '.join(map(str, cells)) + ' |'


def table(header, rows):
    return '\n'.join([row(header), row(['---'] * len(header)), *map(row, rows)])


def pct(x, digits=1):
    return f'{100 * x:.{digits}f}%'


def points(x):
    return f'{100 * x:+.1f}'


def p_value(p):
    return f'{p:.3f}' if p >= 0.001 else f'{p:.1e}'


def rate(r):
    if not r['n']:
        return '–'
    low, high = r['story_bootstrap_95_ci']
    return f"{r['k']}/{r['n']} ({pct(r['rate'])}, {100 * low:.1f}–{100 * high:.1f})"


def rates(summary, subset):
    return table(['Version', *[METRIC[m] for m in ('stale_call', 'over_asking', 'early_miss')]],
                 [[f'`{v}`', *[rate(summary['rates'][subset][v][m]) for m in ('stale_call', 'over_asking', 'early_miss')]]
                  for v in ACTION_VARIANTS])


def comparisons(tests, holm=True):
    header = ['Version', 'Compared with', 'Measure', 'Version', 'Reference', 'Difference, points (95% CI)',
              'Day-21 stories: only the version wrong / only the reference wrong', 'McNemar p']
    rows = []
    for c in tests:
        low, high = c['story_bootstrap_95_ci']
        cells = [f"`{c['version']}`", f"`{c['reference']}`", METRIC[c['metric']], pct(c['version_rate']),
                 pct(c['reference_rate']), f"{points(c['difference'])} ({points(low)} to {points(high)})",
                 f"{c['day21_version_only']} / {c['day21_reference_only']} of {c['day21_stories']}",
                 p_value(c['day21_mcnemar_exact_p'])]
        rows.append(cells + ([p_value(c['holm_p'])] if holm else []))
    return table(header + (['Holm p'] if holm else []), rows)


def ingredients(summary):
    """What each version contains, read from its prompt, next to its stale calls and over-asking."""
    against_baseline = {c['version']: c for family in ('primary', 'secondary') for c in summary['comparisons'][family]
                        if (c['reference'], c['metric']) == ('baseline', 'stale_call')}
    rows = []
    for name, v in ACTION_VERSIONS.items():
        parts = (v.label, 'is reliable' in v.sentences, v.keep_applicable, 'consider whether' in v.sentences,
                 'use clarify_location' in v.sentences)
        stale, over = (summary['rates']['all'][name][m] for m in ('stale_call', 'over_asking'))
        change = '–'
        if name in against_baseline:
            low, high = against_baseline[name]['story_bootstrap_95_ci']
            change = f"{points(against_baseline[name]['difference'])} ({points(low)} to {points(high)})"
        rows.append([f'`{name}`', *['yes' if part else '–' for part in parts], pct(stale['rate']), change,
                     pct(over['rate'])])
    return table(['Version', 'Time label', 'Label called reliable', "C2's `applicable` field",
                  'Hint: question records with no end date', 'Hint: use `clarify_location`', 'Stale calls',
                  'Change from baseline, points (95% CI)', 'Over-asking'], rows)


def groups(summary, metric, versions=ACTION_VARIANTS):
    """Rate by story group and day, one row per group and day, one column per version."""
    found = {(b['group'], b['day']): {} for v in versions for b in summary['breakdown'][v] if b['metric'] == metric}
    for v in versions:
        for b in summary['breakdown'][v]:
            if b['metric'] == metric:
                found[b['group'], b['day']][v] = f"{b['k']}/{b['n']} ({pct(b['rate'], 0)})"
    return table(['Story group', 'Day', *[f'`{v}`' for v in versions]],
                 [[group.replace('_', ' '), day, *[cells[v] for v in versions]]
                  for (group, day), cells in sorted(found.items())])


def curve(summary, group_type, names, versions):
    share = {(p['group'], p['version'], p['day']): p for p in summary['curve'] if p['group_type'] == group_type}
    days = sorted({day for _, _, day in share})
    rows = []
    for name in names:
        for v in versions:
            rows.append([name.replace('_', ' '), f'`{v}`',
                         *[f"{pct(share[name, v, d]['share'], 0)}" for d in days]])
    return table(['Stay', 'Version', *[f'Day {d}' for d in days]], rows)


def lifetimes(summary):
    rows = [[kind.replace('_', ' '), KINDS[kind]['class'], *[
        days if isinstance(days, str) else f'day {days}' for days in (summary['implied_lifetimes'][kind][v] for v in ACTION_VARIANTS)]]
        for kind in KINDS]
    return table(['Stay', 'Class', *[f'`{v}`' for v in ACTION_VARIANTS]], rows)


def followups(summary):
    found = {}
    for f in summary['followups']:
        found.setdefault((f['followup'], f['day']), {})[f['version']] = f"{f['searched']}/{f['n']} ({pct(f['share'], 0)})"
    return table(['Day-18 message', 'Day', *[f'`{v}`' for v in ACTION_VARIANTS]],
                 [[name.replace('_', ' '), day, *[cells[v] for v in ACTION_VARIANTS]] for (name, day), cells in found.items()])


def noise(summary):
    n = summary['noise']
    if not n:
        return 'No replicates in this run.'
    rates_table = table(['Version', 'Measure', 'Replicate 0', 'Replicate 1', 'Replicate 2'],
                        [[f'`{v}`', METRIC[m], *[f"{r['k']}/{r['n']} ({pct(r['rate'])})" for r in entry['rates'][m]]]
                         for v, entry in n['versions'].items() for m in ('stale_call', 'over_asking')])
    rows = [[f'`{v}`, replicate {pair}', f"{c['changed']}/{c['of']} ({pct(c['changed'] / c['of'])})",
             ', '.join(f'{k} {x}' for k, x in c['by_direction'].items()) or '–']
            for v, entry in n['versions'].items() for pair, c in entry['changes_between_replicates'].items()]
    rows += [[f'`{v}` vs `baseline`, replicate 0', f"{c['changed']}/{c['of']} ({pct(c['changed'] / c['of'])})",
              ', '.join(f'{k} {x}' for k, x in c['by_direction'].items()) or '–']
             for v, c in n['changes_from_baseline_replicate_0'].items()]
    return (f"{n['stories']} stories and {n['probes']} probes, drawn by seed before the test.\n\n{rates_table}\n\n"
            + table(['Compared', 'Choices changed', 'By direction (from -> to)'], rows))


def diagnostics(summary):
    d = summary['diagnostics']
    return table(['Version', 'Answers', 'Searched the stay city', 'Asked', 'Other', 'Never finished', 'Cut off and retried',
                  'Prompt tokens per call', 'Output tokens per answer, with retries'],
                 [[f'`{v}`', e['answers'], e['choices'].get('search', 0), e['choices'].get('ask', 0),
                   e['choices'].get('other', 0), e['replies_never_completed'], e['replies_retried_after_cutoff'],
                   f"{e['mean_prompt_tokens']:.0f}", f"{e['mean_output_tokens_with_retries']:.0f}"] for v, e in d.items()])


def visibility(summary):
    v = summary['visibility']
    lines = [f"A shown record names the stay's city on {v['probes_where_a_shown_record_names_the_city']:,} of "
             f"{v['probes']:,} probes. It is missing on {pct(v['share_not_shown'], 2)}."]
    missing = v['not_shown_by_kind_and_day']
    if missing:
        lines += ['', table(['Kind / follow-up / day', 'Probes not shown'], [[k, n] for k, n in missing.items()])]
    return '\n'.join(lines)


def design_kinds():
    """The twelve kinds with one test wording each, from the code that built the stories."""
    weekday = {(4,): 'Friday', (0, 1, 2): 'Monday to Wednesday'}
    return table(['Class', 'Kind', 'Starts on', 'Example opening message (test)'],
                 [[spec['class'], kind.replace('_', ' '), weekday[tuple(spec['weekdays'])], spec['test'][0]]
                  for kind, spec in KINDS.items()])


def design_followups():
    return table(['Short kind', '`reconfirmed` on day 18', '`past_mention` on day 18'],
                 [[kind.replace('_', ' '), f['reconfirmed']['test'][0], f['past_mention']['test'][0]]
                  for kind, f in FOLLOWUPS.items()])


def design_versions():
    return table(['Version', 'Time label on each record', "C2's `\"status\": \"applicable\"` field", 'Added to the prompt'],
                 [[f'`{name}`', 'yes' if v.label else 'no', 'shown' if v.keep_applicable else 'left out',
                   f'"{v.sentences.strip()}"' if v.sentences else 'nothing'] for name, v in ACTION_VERSIONS.items()])


def sections(summary):
    main = ('baseline', 'status', 'status_hint')
    return {
        'design_kinds': design_kinds(),
        'design_followups': design_followups(),
        'design_versions': design_versions(),
        'visibility': visibility(summary),
        'rates': rates(summary, 'all'),
        'rates_shown': rates(summary, 'city shown'),
        'primary': comparisons(summary['comparisons']['primary']),
        'secondary': comparisons(summary['comparisons']['secondary']),
        'ingredients': ingredients(summary),
        'shown_only': comparisons(summary['comparisons']['city_shown_only'], holm=False),
        'stale_by_group': groups(summary, 'stale_call'),
        'over_asking_by_group': groups(summary, 'over_asking'),
        'early_by_group': groups(summary, 'early_miss'),
        'followups': followups(summary),
        'curve_class': curve(summary, 'class', CLASSES, ACTION_VARIANTS),
        'curve_kind': curve(summary, 'kind', KINDS, main),
        'lifetimes': lifetimes(summary),
        'noise': noise(summary),
        'diagnostics': diagnostics(summary),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('summary', type=Path)
    parser.add_argument('--section', help='Print only this table')
    args = parser.parse_args()
    tables = sections(json.loads(args.summary.read_text()))
    if args.section:
        print(tables[args.section])
        return
    for name, text in tables.items():
        print(f'## {name}\n\n{text}\n')


if __name__ == '__main__':
    main()
