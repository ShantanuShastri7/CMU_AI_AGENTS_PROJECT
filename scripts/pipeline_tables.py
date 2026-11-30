"""Print the phase 4 tables as Markdown, straight from a *_summary.json file.

    python3 scripts/pipeline_tables.py results/pipeline_fix/test_summary.json [--section NAME]

Every table in results/pipeline_fix/RESULTS.md that describes a run comes from this output.
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from memory_canvas.error_attribution import CAUSE, STEPS  # noqa: E402
from memory_canvas.pipeline_report import CONFIGS, STORAGE  # noqa: E402
from trust_curve_tables import p_value, pct, points, table  # noqa: E402

LABEL = {'r0_e0': 'R0+E0 (current)', 'r1_e0': 'R1+E0', 'r2_e0': 'R2+E0', 'k32_e0': 'K32+E0', 'r0_e1': 'R0+E1',
         'r1_e1': '**R1+E1**', 'r2_e1': 'R2+E1', 'store2400_r0_e0': 'R0+E0', 'store2400_r0_e1': 'R0+E1'}
STORE_LABEL = {config: '2,400 bytes' if config.startswith('store2400') else 'Full archive' for config in CONFIGS}
MEASURE = {'full_timeline': 'Full timeline', 'before': 'Before', 'during': 'During', 'after': 'After',
           'action': 'All action probes', 'stale_call': 'Stale calls', 'clarification': 'Asked',
           'historical': 'Historical recall', 'durable': 'Durable recall'}
STEP = {'extraction': 'Extraction: no single record had what was needed', 'evicted': 'Storage: evicted',
        'ranking': 'Retrieval: not in the top 8 keys', 'date_check': "Retrieval: hidden by C2's date check",
        'packing': 'Retrieval: did not fit the prompt budget', 'reader': 'Reader: it was shown'}


def rate(r, interval=False):
    if not r['n']:
        return '–'
    text = f"{r['k']}/{r['n']} ({pct(r['rate'])}"
    if interval and r['timeline_bootstrap_95_ci']:
        low, high = r['timeline_bootstrap_95_ci']
        text += f', {100 * low:.1f}–{100 * high:.1f}'
    return text + ')'


def configs_table():
    rows = []
    for config, options in CONFIGS.items():
        condition = options.get('conditions', ['C2'])[0]
        rest = {k: v for k, v in options.items() if k != 'conditions'}
        rows.append([f'`{config}`', STORE_LABEL[config], f'`{condition}`', LABEL[config].replace('**', ''),
                     ', '.join(f'`{k} = {json.dumps(v)}`' for k, v in rest.items()) or 'none'])
    return table(['Config', 'Store', 'Condition', 'Levels', 'Options changed from R0+E0'], rows)


def results(summary, measures, interval=()):
    return table(['Store', 'Config', *[MEASURE[m] for m in measures]],
                 [[STORE_LABEL[c], LABEL[c], *[rate(summary['rates'][c][m], m in interval) for m in measures]]
                  for c in CONFIGS])


def comparisons(tests):
    rows = []
    for c in tests:
        low, high = c['timeline_bootstrap_95_ci']
        store = '2,400 bytes: ' if c['version'].startswith('store2400') else ''
        rows.append([store + LABEL[c['version']].replace('**', ''), LABEL[c['reference']], MEASURE[c['measure']],
                     f"{c['version_k']}/{c['probes']} ({pct(c['version_rate'])})",
                     f"{c['reference_k']}/{c['probes']} ({pct(c['reference_rate'])})",
                     f"{points(c['difference'])} ({points(low)} to {points(high)})",
                     f"{c['timelines_version_only']} / {c['timelines_reference_only']} of {c['timelines']}",
                     p_value(c['mcnemar_exact_p']), p_value(c['holm_p'])])
    return table(['Config', 'Compared with', 'Measure', 'Config', 'Reference', 'Difference, points (95% CI)',
                  'Timelines: only the config / only the reference', 'McNemar p', 'Holm p'], rows)


def trips(summary):
    rows = []
    for config in CONFIGS:
        t = summary['trips'][config]
        rows.append([STORE_LABEL[config], LABEL[config],
                     *[f"{t['stored'][kind]['trips']}/{t['probes']}" for kind in STORAGE],
                     rate(t['can_be_pinned']), rate(t['shown']),
                     *[f"{t[key]['right']}/{t[key]['probes']}" for key in ('when_shown', 'when_not_shown')]])
    return table(['Store', 'Config', 'One record', 'Split over one message', 'Not both extracted',
                  'Could be pinned', 'City shown', 'Right when shown', 'Right when not shown'], rows)


def storage_by_prompt(summary):
    """How trips were stored under each prompt, and how often each storage led to the right answer."""
    rows = []
    for config in ('r0_e0', 'r0_e1', 'r1_e0', 'r1_e1'):
        t = summary['trips'][config]
        rows.append([LABEL[config], *[f"{t['stored'][kind]['right']}/{t['stored'][kind]['trips']}" for kind in STORAGE]])
    return table(['Config', 'One record: right / trips', 'Split: right / trips', 'Not both: right / trips'], rows)


def causes(summary, reading):
    runs = [(LABEL[config].replace('**', ''), summary['error_causes'][config]) for config in summary['error_causes']]
    rows = [['Errors', *[run['errors'] for _, run in runs]],
            ['Wrong during-trip / stale calls / both at once',
             *[f"{run['wrong_during']} / {run['stale_calls']} / {run['both']}" for _, run in runs]]]
    for step in STEPS:
        counts = [run[reading]['by_step'].get(step, 0) for _, run in runs]
        if any(counts):
            rows.append([STEP[step], *[f"{k} ({pct(k / run['errors'])})" if run['errors'] else '0'
                                       for k, (_, run) in zip(counts, runs)]])
    for cause in dict.fromkeys(CAUSE.values()):
        counts = [run[reading]['by_cause'].get(cause, 0) for _, run in runs]
        if any(counts):
            rows.append([f'**All {cause} errors**', *[f"**{k} ({pct(k / run['errors'])})**" if run['errors'] else '0'
                                                      for k, (_, run) in zip(counts, runs)]])
    return table(['', *[name for name, _ in runs]], rows)


def context(summary):
    rows = []
    for config, run in summary['error_causes'].items():
        c = run['context']
        shown, hidden = (c['during_probes_with_a_city_answer'][key] for key in ('city shown', 'city not shown'))
        rows.append([LABEL[config].replace('**', ''), f"{shown['right']}/{shown['probes']}",
                     f"{hidden['right']}/{hidden['probes']}",
                     f"{c['probes_whose_question_matches_no_stored_memory']}/{c['action_probes']}",
                     f"{c['probes_with_more_keys_than_top_k']}/{c['action_probes']}"])
    return table(['Config', 'City shown: right / probes', 'Not shown: right / probes',
                  'Questions sharing no word with any memory', 'Probes with more than 8 keys'], rows)


def cost(summary):
    return table(['Store', 'Config', 'Reader input tokens per probe', 'Reader output tokens per probe',
                  'Reader calls per probe', 'Extraction tokens per timeline (input / output)',
                  'Planner calls per probe', 'Planner tokens per probe (input / output)'],
                 [[STORE_LABEL[c], LABEL[c], f"{e['reader_input_tokens_per_probe']:,.0f}",
                   f"{e['reader_output_tokens_per_probe']:,.0f}", f"{e['reader_calls_per_probe']:.2f}",
                   f"{e['extraction_input_tokens_per_timeline']:,.0f} / {e['extraction_output_tokens_per_timeline']:,.0f}",
                   f"{e['planner_calls_per_probe']:.2f}" if e['planner_calls_per_probe'] else '0',
                   f"{e['planner_input_tokens_per_probe']:,.0f} / {e['planner_output_tokens_per_probe']:,.0f}"]
                  for c, e in summary['cost'].items()])


def replies(summary):
    return table(['Store', 'Config', 'Never finished', 'Cut off and retried', 'Action probes with no valid call',
                  'Text probes with no text', 'Records dropped by the token budget'],
                 [[STORE_LABEL[c], LABEL[c], e['replies_never_finished'], e['replies_retried_after_cutoff'],
                   e['action_probes_with_no_valid_call'], e['text_probes_with_no_text'],
                   e['records_dropped_by_token_budget']] for c, e in summary['cost'].items()])


def planner(summary):
    rows = []
    for config, e in summary['cost'].items():
        if 'planner_modes' in e:
            rows.append([LABEL[config], f"{e['planner_questions_where_the_terms_were_the_question']}/{e['probes']}",
                         ', '.join(f'{name} {n}' for name, n in e['planner_modes'].items())])
    return table(['Config', 'Probes where the terms were the question itself', 'Planned modes, by probe type'], rows)


def noise(summary):
    if not summary['noise']:
        return 'No replicates in this run.'
    entry = next(iter(summary['noise'].values()))
    rates = [[LABEL[c], MEASURE[m], *[rate(r) for r in e['rates'][m]]]
             for c, e in summary['noise'].items() for m in e['rates']]
    changes = [[LABEL[c], *[f"{k}/{e['probes']} ({pct(k / e['probes'])})"
                            for k in e['answers_changed_between_replicates'].values()]]
               for c, e in summary['noise'].items()]
    pairs = [f'Replicate {pair}' for pair in entry['answers_changed_between_replicates']]
    return (f"{entry['timelines']} timelines and {entry['probes']} probes, drawn by seed before the test.\n\n"
            + table(['Config', 'Measure', 'Replicate 0', 'Replicate 1', 'Replicate 2'], rates) + '\n\n'
            + table(['Answers changed', *pairs], changes))


def sections(summary):
    return {
        'configs': configs_table(),
        'results': results(summary, ('full_timeline', 'during', 'before', 'after', 'stale_call'),
                           interval=('full_timeline', 'during')),
        'results_other': results(summary, ('action', 'clarification', 'historical', 'durable')),
        'primary': comparisons(summary['comparisons']['primary']),
        'secondary': comparisons(summary['comparisons']['secondary']),
        'trips': trips(summary),
        'storage_by_prompt': storage_by_prompt(summary),
        'causes_single': causes(summary, 'single'),
        'causes_combined': causes(summary, 'combined'),
        'context': context(summary),
        'cost': cost(summary),
        'replies': replies(summary),
        'planner': planner(summary),
        'noise': noise(summary),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('summary', type=Path)
    parser.add_argument('--section', help='Print only this table')
    args = parser.parse_args()
    found = sections(json.loads(args.summary.read_text()))
    if args.section:
        print(found[args.section])
        return
    for name, text in found.items():
        print(f'## {name}\n\n{text}\n')


if __name__ == '__main__':
    main()
