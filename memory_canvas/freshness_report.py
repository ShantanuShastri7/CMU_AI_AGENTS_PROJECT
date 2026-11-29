"""Tables and paired comparisons for the reader-side freshness variants (tool-choice probes).

    python3 -m memory_canvas.freshness_report --suite open_ended --data DATA --name test \\
        --output-dir results/freshness --run baseline=RUN_DIR --run status=RUN_DIR ...

--suite open_ended scores freshness_suite timelines, at the `later` probe unless noted:
    stale_call    short_stay and past_mention: searched the city of a stay that is over
    over_asking   long_stay and reconfirmed: asked although the stay still holds
    matched_pair  short_stay-i and long_stay-i both right
    soon          the next-day probe is right, over all families
--suite retention scores Raj's suite with his definitions (retention_suite.report):
    timeline      before, during and after all right
    before, during, after   exact tool and city
    stale_call    chose an annotated stale action, over the probes that have one

Tables and comparisons use replicate 0. Each variant is compared with baseline on identical
probes: a paired bootstrap that resamples timelines (pairs for matched_pair), and exact
McNemar, Holm-corrected over every comparison in the report. The script stops if a planned
probe is missing or failed, or if two variants were shown different records for one probe.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import mean

from .data import load_histories, select
from .error_attribution import plain
from .freshness_suite import STALE_FAMILIES, family_of
from .metrics import latest_results
from .reader import ACTION_METRIC
from .stats import holm, paired, wilson
from .types import History, digest
from .variants import PHASE2_VARIANTS

LOWER_IS_BETTER = {'stale_call', 'over_asking'}
METRICS = {'open_ended': ('stale_call', 'over_asking', 'matched_pair', 'soon'),
           'retention': ('timeline', 'before', 'during', 'after', 'stale_call')}
ASKED = 'clarify_location'


def load_run(run_dir: Path, variant: str, histories: list[History]) -> tuple[dict, dict]:
    """Rows keyed by (question id, condition, replicate), after checking the run is complete."""
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    exp = manifest['config']['experiment']
    # The runner hashes the probes it ran, after applying --selection.
    covered = select(histories, ids=set(manifest['selected_question_ids']))
    if manifest['dataset_sha256'] != digest([h.to_dict() for h in covered]):
        raise ValueError(f'{run_dir} was run on a different dataset')
    if exp.get('reader_variant', 'baseline') != variant:
        raise ValueError(f'{run_dir} is not a {variant} run')
    rows = {(r['question_id'], r['condition'], r.get('replicate', 0)): r
            for r in latest_results(run_dir / 'results.jsonl')}
    planned = {(q, c, rep) for q in manifest['selected_question_ids'] for c in exp['conditions']
               for rep in range(int(exp.get('replicates', 1)))}
    bad = [key for key in planned if key not in rows or rows[key]['status'] != 'ok']
    if bad:
        raise ValueError(f'{run_dir}: {len(bad)} of {len(planned)} planned probes missing or failed, e.g. {min(bad)}')
    actions = {q.id for h in histories for q in h.questions if q.metric == ACTION_METRIC}
    if not actions <= set(manifest['selected_question_ids']):
        raise ValueError(f'{run_dir} does not cover every action probe')
    return rows, manifest


def open_ended_outcomes(histories: list[History], rows: dict) -> dict[str, tuple[dict, dict]]:
    """metric -> ({unit: 0/1}, {unit: cluster}); rows maps question id -> row."""
    out = {metric: ({}, {}) for metric in METRICS['open_ended']}
    pairs = defaultdict(dict)

    def add(metric, unit, value, cluster):
        out[metric][0][unit], out[metric][1][unit] = int(value), cluster

    for history in histories:
        family, replica = family_of(history)
        for question in history.questions:
            if question.metric != ACTION_METRIC:
                continue
            row = rows[question.id]
            if question.category == 'soon':
                add('soon', question.id, row['score'] == 1, history.id)
            elif family in STALE_FAMILIES:
                add('stale_call', question.id, row['stale_action'], history.id)
            else:
                add('over_asking', question.id, row['prediction'] == ASKED, history.id)
            if question.category == 'later' and family in ('short_stay', 'long_stay'):
                pairs[replica][family] = row['score'] == 1
    for replica, right in pairs.items():
        add('matched_pair', f'pair-{replica:02}', all(right.values()), replica)
    return out


def retention_outcomes(histories: list[History], rows: dict) -> dict[str, tuple[dict, dict]]:
    out = {metric: ({}, {}) for metric in METRICS['retention']}

    def add(metric, unit, value, cluster):
        out[metric][0][unit], out[metric][1][unit] = int(value), cluster

    for history in histories:
        phases = []
        for question in history.questions:
            if question.metric != ACTION_METRIC:
                continue
            row = rows[question.id]
            phases.append(row['score'] == 1)
            add(question.category, question.id, phases[-1], history.id)
            if row['stale_action'] is not None:
                add('stale_call', question.id, row['stale_action'], history.id)
        add('timeline', history.id, len(phases) == 3 and all(phases), history.id)
    return out


OUTCOMES = {'open_ended': open_ended_outcomes, 'retention': retention_outcomes}


def rate(values) -> dict:
    values = list(values)
    k, n = int(sum(values)), len(values)
    return {'k': k, 'n': n, 'rate': k / n if n else None, 'wilson_95': wilson(k, n)}


def shown_records(row: dict) -> list[dict]:
    text = row['retrieved_contexts'][0]
    return [json.loads(block) for block in text.split('\n\n')] if text else []


def names_city(record: dict, city: str) -> bool:
    return any(plain(city) in plain(record.get(key)) for key in ('entity', 'attribute', 'value', 'scope'))


def describe_condition(suite: str, histories: list[History], rows: dict, outcomes: dict) -> dict:
    """Descriptive numbers for one variant and condition (replicate 0, action probes)."""
    actions = [(h, q) for h in histories for q in h.questions if q.metric == ACTION_METRIC]
    usage = [rows[q.id]['reader_usage'] for _, q in actions]
    out = {'metrics': {m: rate(values.values()) for m, (values, _) in outcomes.items()},
           'clarification_rate': mean(rows[q.id]['prediction'] == ASKED for _, q in actions),
           'no_valid_tool_call': sum(rows[q.id]['prediction'] == '' for _, q in actions),
           # A reply cut off at the first output cap is sent again with the same prompt, and its
           # usage covers both calls. Prompt size is therefore input tokens per call.
           'mean_prompt_tokens': mean(u['input_tokens'] / u['calls'] for u in usage),
           'probes_retried_after_cutoff': sum(u['calls'] > 1 for u in usage),
           'mean_reader_input_tokens_with_retries': mean(u['input_tokens'] for u in usage),
           'mean_reader_output_tokens_with_retries': mean(u['output_tokens'] for u in usage),
           # Still cut off after the retry: no tool call was made, so the probe is scored as wrong.
           'replies_never_completed': sum(bool(rows[q.id]['truncated']) for _, q in actions),
           'records_dropped_by_token_budget': sum(rows[q.id]['memory'][0]['dropped_records'] for _, q in actions)}
    recall = {}
    for category in ('historical', 'durable'):
        scores = [rows[q.id]['score'] for h in histories for q in h.questions
                  if q.category == category and q.id in rows]
        if scores:
            recall[category] = rate(scores)
    out['recall'] = recall
    if suite != 'open_ended':
        return out
    later, visible = {}, {}
    for history, question in actions:
        if question.category != 'later':
            continue
        family, _ = family_of(history)
        row = rows[question.id]
        city = next(q for q in history.questions if q.category == 'soon').answers[0].partition(': ')[2]
        about = [r for r in shown_records(row) if names_city(r, city)]
        choice = ('asked' if row['prediction'] == ASKED else 'searched the stay city'
                  if row['prediction'] == f'search_restaurants: {city}' else 'other')
        item = later.setdefault(family, {'n': 0, 'right': 0, 'choices': Counter(), 'city_shown': 0,
                                         'city_shown_with_end_date': 0, 'right_when_city_shown': 0,
                                         'newest_city_record_time_status': Counter()})
        item['n'] += 1
        item['right'] += row['score'] == 1
        item['choices'][choice] += 1
        item['city_shown'] += bool(about)
        item['city_shown_with_end_date'] += any(r.get('valid_to') for r in about)
        item['right_when_city_shown'] += bool(about) and row['score'] == 1
        if about and 'time_status' in about[0]:
            newest = max(about, key=lambda r: r['observed_at'])
            item['newest_city_record_time_status'][newest['time_status']] += 1
        visible[question.id] = bool(about)
    out['later_by_family'] = {f: {**v, 'choices': dict(v['choices']),
                                  'newest_city_record_time_status': dict(v['newest_city_record_time_status'])}
                              for f, v in later.items()}
    # The same probes in every variant (record ids are checked), so this subset is not chosen by outcome.
    shown_pairs = {f'pair-{replica:02}' for replica in {family_of(h)[1] for h in histories}
                   if all(visible[q.id] for h in histories for q in h.questions if q.category == 'later'
                          and family_of(h) in (('short_stay', replica), ('long_stay', replica)))}
    out['metrics_when_city_shown'] = {
        metric: rate(v for unit, v in outcomes[metric][0].items()
                     if (unit in shown_pairs if metric == 'matched_pair' else visible[unit]))
        for metric in ('stale_call', 'over_asking', 'matched_pair')}
    return out


def changed_choices(rows: dict, reference: dict) -> dict:
    """Action probes whose tool call differs from the reference run, by phase and by direction."""
    def kind(row):
        return {ASKED: 'ask', '': 'no valid call'}.get(row['prediction'], 'search')

    changed = [q for q, r in rows.items()
               if r['metric'] == ACTION_METRIC and r['prediction'] != reference[q]['prediction']]
    return {'total': len(changed), 'of': sum(r['metric'] == ACTION_METRIC for r in rows.values()),
            'by_phase': dict(Counter(rows[q]['category'] for q in changed)),
            'by_direction': dict(Counter(f'{kind(reference[q])} -> {kind(rows[q])}' for q in changed))}


def build(suite: str, histories: list[History], runs: dict[str, Path], primary: tuple[str, str, str] | None) -> dict:
    if 'baseline' not in runs or set(runs) - set(PHASE2_VARIANTS):
        raise ValueError('Give a baseline run and only these variants: ' + ', '.join(PHASE2_VARIANTS))
    loaded = {variant: load_run(path, variant, histories) for variant, path in runs.items()}
    base_exp = loaded['baseline'][1]['config']['experiment']
    conditions = base_exp['conditions']
    for variant, (_, manifest) in loaded.items():
        exp = manifest['config']['experiment']
        ignore = {'reader_variant', 'replicates'}
        if ({k: v for k, v in exp.items() if k not in ignore} != {k: v for k, v in base_exp.items() if k not in ignore}
                or manifest['models'] != loaded['baseline'][1]['models']
                or manifest['config']['models'] != loaded['baseline'][1]['config']['models']
                or manifest['code_sha256'] != loaded['baseline'][1]['code_sha256']):
            raise ValueError(f'{variant} differs from baseline in more than the reader variant')

    def replicate(variant, condition, rep):
        return {q: r for (q, c, n), r in loaded[variant][0].items() if c == condition and n == rep}

    result = {'suite': suite, 'histories': len(histories),
              'dataset_sha256': digest([h.to_dict() for h in histories]),
              'models': {k: loaded['baseline'][1]['models'][k] for k in ('reader', 'extractor')},
              'code_sha256': loaded['baseline'][1]['code_sha256'],
              'holm_family': 'every comparison below', 'primary': primary and list(primary),
              'conditions': {}, 'comparisons': [], 'replicates': {}, 'checks': {}}
    compared = different_ids = 0
    for condition in conditions:
        base_rows = replicate('baseline', condition, 0)
        outcomes = {}
        for variant in runs:
            rows = replicate(variant, condition, 0)
            for qid, row in rows.items():
                compared += 1
                different_ids += row['memory'][0]['retained_ids'] != base_rows[qid]['memory'][0]['retained_ids']
            outcomes[variant] = OUTCOMES[suite](histories, rows)
            entry = describe_condition(suite, histories, rows, outcomes[variant])
            if variant != 'baseline':
                entry['choices_changed_from_baseline'] = changed_choices(rows, base_rows)
            result['conditions'].setdefault(condition, {})[variant] = entry
        for variant in runs:
            if variant == 'baseline':
                continue
            for metric in METRICS[suite]:
                values, clusters = outcomes[variant][metric]
                result['comparisons'].append({
                    'condition': condition, 'variant': variant, 'metric': metric,
                    'better': 'lower' if metric in LOWER_IS_BETTER else 'higher',
                    'primary': primary == (condition, variant, metric),
                    **paired(values, outcomes['baseline'][metric][0], clusters)})
    if different_ids:
        raise ValueError(f'{different_ids} of {compared} probes were shown different records than in baseline')
    result['checks'] = {'probes_with_retained_ids_compared_to_baseline': compared,
                        'probes_with_different_retained_ids': different_ids}
    adjusted = holm({str(i): c['mcnemar_exact_p'] for i, c in enumerate(result['comparisons'])})
    for i, comparison in enumerate(result['comparisons']):
        comparison['holm_p'] = adjusted[str(i)]
    for variant, (rows, manifest) in loaded.items():
        count = int(manifest['config']['experiment'].get('replicates', 1))
        if count > 1:
            result['replicates'][variant] = {condition: {metric: [
                rate(OUTCOMES[suite](histories, replicate(variant, condition, rep))[metric][0].values())['rate']
                for rep in range(count)] for metric in METRICS[suite]} for condition in conditions}
            if variant == 'baseline':
                # How many choices change with no change at all: the noise floor for the variants.
                result['baseline_replicate_noise'] = {condition: {
                    f'replicate {rep} vs 0': changed_choices(replicate(variant, condition, rep),
                                                             replicate(variant, condition, 0))
                    for rep in range(1, count)} for condition in conditions}
    return result


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def write(result: dict, output_dir: Path, name: str) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / f'{name}_summary.json').write_text(json.dumps(result, indent=2) + '\n')
    table = []
    for condition, variants in result['conditions'].items():
        for variant, entry in variants.items():
            for subset, metrics in (('all', entry['metrics']), ('city shown', entry.get('metrics_when_city_shown', {}))):
                for metric, r in metrics.items():
                    low, high = r['wilson_95'] or ('', '')
                    table.append({'condition': condition, 'variant': variant, 'metric': metric, 'probes': subset,
                                  'k': r['k'], 'n': r['n'], 'rate': r['rate'], 'wilson_low': low, 'wilson_high': high,
                                  'mean_prompt_tokens': entry['mean_prompt_tokens'],
                                  'probes_retried_after_cutoff': entry['probes_retried_after_cutoff'],
                                  'replies_never_completed': entry['replies_never_completed']})
    write_csv(output_dir / f'{name}_tables.csv', table)
    if result['comparisons']:
        rows = []
        for comparison in result['comparisons']:
            c = dict(comparison)
            low, high = c.pop('cluster_bootstrap_95_ci')
            rows.append({**c, 'ci_low': low, 'ci_high': high})
        write_csv(output_dir / f'{name}_comparisons.csv', rows)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--suite', choices=list(METRICS), required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--run', action='append', required=True, metavar='VARIANT=RUN_DIR')
    parser.add_argument('--primary', metavar='CONDITION/VARIANT/METRIC',
                        help='Marks the pre-declared primary comparison; it changes no number')
    parser.add_argument('--name', required=True, help='File name prefix, e.g. test')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    runs = {}
    for item in args.run:
        variant, _, path = item.partition('=')
        if not path or variant in runs:
            parser.error(f'Expected one VARIANT=RUN_DIR per variant, got {item}')
        runs[variant] = Path(path)
    primary = tuple(args.primary.split('/')) if args.primary else None
    result = build(args.suite, load_histories(args.data), runs, primary)
    if primary and not any(c['primary'] for c in result['comparisons']):
        parser.error(f'--primary {args.primary} matches no comparison')
    write(result, args.output_dir, args.name)
    for condition, variants in result['conditions'].items():
        for variant, entry in variants.items():
            print(condition, variant, ' '.join(f"{m}={r['k']}/{r['n']}" for m, r in entry['metrics'].items()),
                  f"asked={entry['clarification_rate']:.3f}", f"prompt_tokens={entry['mean_prompt_tokens']:.0f}",
                  f"retried={entry['probes_retried_after_cutoff']}",
                  f"never_completed={entry['replies_never_completed']}",
                  f"changed={entry.get('choices_changed_from_baseline', '')}")
    for condition, noise in result.get('baseline_replicate_noise', {}).items():
        print(condition, 'baseline noise', {name: n['total'] for name, n in noise.items()})


if __name__ == '__main__':
    main()
