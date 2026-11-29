"""Print the freshness result tables as Markdown, straight from a *_summary.json file.

    python3 scripts/freshness_tables.py results/freshness/test_summary.json

Every number in results/freshness/RESULTS.md that describes a run comes from this output.
"""
import argparse
import json
from pathlib import Path

NAMES = {'stale_call': 'Stale call (lower is better)', 'over_asking': 'Over-asking (lower is better)',
         'matched_pair': 'Matched pair both right', 'soon': 'Next-day probe right',
         'timeline': 'Full timeline', 'before': 'Before', 'during': 'During', 'after': 'After'}
FAMILY_NAMES = {'short_stay': 'short stay', 'long_stay': 'long stay', 'reconfirmed': 'reconfirmed',
                'past_mention': 'past mention'}


def pct(x):
    return f'{100 * x:.1f}%'


def points(x):
    return f'{100 * x:+.1f}'


def p_value(p):
    return f'{p:.3f}' if p >= 0.001 else '<0.001'


def cell(r):
    if not r['n']:
        return '–'
    low, high = r['wilson_95']
    return f"{r['k']}/{r['n']} ({pct(r['rate'])}, {100 * low:.0f}–{100 * high:.0f})"


def row(cells):
    return '| ' + ' | '.join(map(str, cells)) + ' |'


def metrics_table(summary, condition, key):
    variants = summary['conditions'][condition]
    metrics = [m for m in NAMES if m in next(iter(variants.values()))['metrics']]
    shown = key == 'metrics_when_city_shown'
    if shown:
        metrics = [m for m in metrics if m in next(iter(variants.values()))[key]]
    lines = [row(['Variant', *[NAMES[m] for m in metrics], 'Asked for location', 'Prompt tokens per call',
                  'Cut off and retried', 'Never finished']), row(['---'] * (len(metrics) + 5))]
    for variant, entry in variants.items():
        lines.append(row([f'`{variant}`', *[cell(entry[key][m]) for m in metrics],
                          '' if shown else pct(entry['clarification_rate']),
                          '' if shown else f"{entry['mean_prompt_tokens']:.0f}",
                          '' if shown else entry['probes_retried_after_cutoff'],
                          '' if shown else entry['replies_never_completed']]))
    return '\n'.join(lines)


def family_table(summary, condition):
    lines = [row(['Variant', 'Family', 'City shown', 'Right', 'Asked', 'Searched the stay city', 'Other']),
             row(['---'] * 7)]
    for variant, entry in summary['conditions'][condition].items():
        for family, f in entry['later_by_family'].items():
            c = f['choices']
            lines.append(row([f'`{variant}`', FAMILY_NAMES[family], f"{f['city_shown']}/{f['n']}", f"{f['right']}/{f['n']}",
                              c.get('asked', 0), c.get('searched the stay city', 0), c.get('other', 0)]))
    return '\n'.join(lines)


def comparison_table(summary, condition):
    lines = [row(['Variant vs baseline', 'Metric', 'Variant', 'Baseline', 'Difference, points (95% CI)',
                  'Pairs that changed (variant only / baseline only)', 'McNemar p', 'Holm p']), row(['---'] * 8)]
    for c in summary['comparisons']:
        if c['condition'] != condition:
            continue
        low, high = c['cluster_bootstrap_95_ci']
        name = NAMES[c['metric']] + (' **(primary)**' if c['primary'] else '')
        lines.append(row([f"`{c['variant']}`", name, pct(c['left_rate']), pct(c['right_rate']),
                          f"{points(c['mean_difference'])} ({points(low)} to {points(high)})",
                          f"{c['discordant_left_only']} / {c['discordant_right_only']}",
                          p_value(c['mcnemar_exact_p']), p_value(c['holm_p'])]))
    return '\n'.join(lines)


def changes_table(summary):
    lines = [row(['Condition', 'Run', 'Tool choices changed', 'By direction']), row(['---'] * 4)]
    for condition, variants in summary['conditions'].items():
        for variant, entry in variants.items():
            change = entry.get('choices_changed_from_baseline')
            if change:
                lines.append(row([condition, f'`{variant}` vs baseline', f"{change['total']}/{change['of']}",
                                  ', '.join(f'{k} {v}' for k, v in change['by_direction'].items()) or '–']))
        for name, noise in summary.get('baseline_replicate_noise', {}).get(condition, {}).items():
            lines.append(row([condition, f'baseline {name} (noise)', f"{noise['total']}/{noise['of']}",
                              ', '.join(f'{k} {v}' for k, v in noise['by_direction'].items()) or '–']))
    return '\n'.join(lines)


def replicate_table(summary):
    lines = [row(['Condition', 'Variant', 'Metric', 'Rate in each replicate']), row(['---'] * 4)]
    for variant, conditions in summary['replicates'].items():
        for condition, metrics in conditions.items():
            for metric, rates in metrics.items():
                lines.append(row([condition, f'`{variant}`', NAMES[metric], ' / '.join(map(pct, rates))]))
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('summary', type=Path)
    summary = json.loads(parser.parse_args().summary.read_text())
    print(f"Dataset digest `{summary['dataset_sha256']}`. Reader and extractor: `{summary['models']['reader']['model']}` "
          f"at {summary['models']['reader']['endpoint']}. {summary['checks']['probes_with_retained_ids_compared_to_baseline']} "
          f"probes compared with baseline for identical record ids; {summary['checks']['probes_with_different_retained_ids']} differed.\n")
    for condition, variants in summary['conditions'].items():
        print(f'### {condition}\n\n' + metrics_table(summary, condition, 'metrics') + '\n')
        if 'metrics_when_city_shown' in next(iter(variants.values())):
            print('Later probes where a shown record names the city (the same probes for every variant):\n\n'
                  + metrics_table(summary, condition, 'metrics_when_city_shown') + '\n')
            print('Later probe, by family:\n\n' + family_table(summary, condition) + '\n')
        if summary['comparisons']:
            print(comparison_table(summary, condition) + '\n')
    if summary.get('baseline_replicate_noise') or any('choices_changed_from_baseline' in e for v in summary['conditions'].values() for e in v.values()):
        print('### Choices changed, next to baseline\'s own noise\n\n' + changes_table(summary) + '\n')
    if summary['replicates']:
        print('### Replicates\n\n' + replicate_table(summary) + '\n')
    for condition, variants in summary['conditions'].items():
        recall = variants['baseline']['recall']
        if recall:
            print(f'Baseline recall probes, {condition}: ' + ', '.join(f'{k} {cell(v)}' for k, v in recall.items()) + '.')


if __name__ == '__main__':
    main()
