"""Phase 4 report: does fixing extraction and retrieval raise accuracy on the trip timelines?

Nine configs (CONFIGS) run on the same timelines. The measures are the retention suite's (Raj's):
full-timeline success (all three action probes right), accuracy before, during and after the trip,
stale calls, clarifications and the two recall probes. It also reports how trips were stored,
whether the trip's city was shown, why errors happened (r0_e0 and r1_e1), replicate noise and cost.

Every interval is a percentile bootstrap that resamples whole timelines (2,000 resamples, seed 42).
Each declared comparison has an exact McNemar test on timelines. For stale calls, which can happen
twice in a timeline, the test uses whether the timeline had any. Holm corrects PRIMARY and
SECONDARY separately. Everything else is descriptive.

The report stops if a planned answer is missing or failed, if runs differ in more than their
options, if configs with the same extraction prompt have different facts, or if a retrieval rebuilt
from the saved facts differs from the saved one.

    python3 -m memory_canvas.pipeline_report --data DATA --name test --output-dir DIR \\
        --run r0_e0=RUN_DIR ... --replicates r0_e0=RUN_DIR ... [--exclude TIMELINE_ID ...]
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import json
from pathlib import Path
from statistics import mean

from .data import load_histories, select
from .error_attribution import CAUSE, STEPS, has_memory, names, run_rows, summarize_errors
from .freshness_report import names_city, shown_records
from .memory import RETENTION_CONDITIONS, FactCanvas, applicable, in_force, known_facts
from .metrics import latest_results
from .reader import ACTION_METRIC
from .retention_suite import ACTION_PHASES
from .stats import holm, mcnemar_exact
from .tokens import TokenCounter
from .trust_curve_report import RESAMPLES, SEED, bootstrap_ratio
from .types import Fact, History, Question, QueryPlan, canonical, digest

R1 = {'retrieval': 'pinned'}
R2 = {'planner': 'llm', 'planner_fallback': 'rules'}
E1 = {'extraction_prompt': 'dated_stay'}
STORE = {'conditions': ['C2_pending_active']}
# Each config's options, on top of r0_e0.
CONFIGS = {'r0_e0': {}, 'r1_e0': R1, 'r2_e0': R2, 'k32_e0': {'top_k': 32},
           'r0_e1': E1, 'r1_e1': {**R1, **E1}, 'r2_e1': {**R2, **E1},
           'store2400_r0_e0': STORE, 'store2400_r0_e1': {**STORE, **E1}}
PRIMARY = (('r1_e1', 'r0_e0', 'full_timeline'), ('r1_e1', 'r0_e0', 'during'))
SECONDARY = tuple((version, reference, measure) for version, reference in (
    ('r1_e0', 'r0_e0'), ('r0_e1', 'r0_e0'), ('r2_e0', 'r0_e0'), ('k32_e0', 'r0_e0'),
    ('store2400_r0_e1', 'store2400_r0_e0')) for measure in ('full_timeline', 'during')) + tuple(
    ('r1_e1', 'r0_e0', measure) for measure in ('stale_call', 'historical', 'durable'))
MEASURES = ('full_timeline', 'before', 'during', 'after', 'action', 'stale_call', 'clarification', 'historical', 'durable')
ATTRIBUTED = ('r0_e0', 'r1_e1')
REPLICATED = ('r0_e0', 'r1_e1')
STORAGE = ('one record has the city and dates', 'split across records from one message',
           'city and dates not both extracted')


# ------------------------------------------------------------------------------ loading
def load_run(run_dir: Path, histories: list[History], excluded: frozenset[str],
             replicates: int = 1) -> tuple[dict, dict]:
    """Rows keyed by (question id, replicate), after checking that the run is complete."""
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    chosen = set(manifest['selected_question_ids'])
    if manifest['dataset_sha256'] != digest([h.to_dict() for h in select(histories, ids=chosen)]):
        raise ValueError(f'{run_dir} was run on a different dataset')
    if len(manifest['config']['experiment']['conditions']) != 1:
        raise ValueError(f'{run_dir} must run exactly one condition')
    if int(manifest['config']['experiment'].get('replicates', 1)) != replicates:
        raise ValueError(f'{run_dir} does not have {replicates} replicate(s)')
    rows = {(r['question_id'], r.get('replicate', 0)): r for r in latest_results(run_dir / 'results.jsonl')}
    planned = {(q.id, rep) for h in histories if h.id not in excluded for q in h.questions if q.id in chosen
               for rep in range(replicates)}
    bad = [key for key in planned if key not in rows or rows[key]['status'] != 'ok']
    if bad:
        raise ValueError(f'{run_dir}: {len(bad)} of {len(planned)} planned answers missing or failed, e.g. {min(bad)}')
    return {key: rows[key] for key in planned}, manifest


def check_same_setup(manifests: dict[str, dict]) -> None:
    """Every run must have r0_e0's setup plus exactly its own options."""
    def setup(manifest, ignore=()):
        exp = {k: v for k, v in manifest['config']['experiment'].items() if k not in ignore}
        return exp, manifest['config']['models'], manifest['models'], manifest['code_sha256']

    base_exp, *base_rest = setup(manifests['r0_e0'])
    for name, manifest in manifests.items():
        config = name.removesuffix(' (replicates)')
        exp, *rest = setup(manifest)
        expected = {**base_exp, **CONFIGS[config], **({'replicates': 3} if name != config else {})}
        if exp != expected or rest != base_rest:
            raise ValueError(f'{name} differs from r0_e0 in more than its own options')


def load_facts(run_dir: Path, history: History) -> tuple[list[Fact], dict]:
    saved = json.loads((run_dir / 'stores' / f'{digest(history.id)[:24]}.json').read_text())
    return [Fact(**f) for f in saved['facts']], saved['logical_ingest_usage']


def check_retrieval(history: History, facts: list[Fact], rows: dict, exp: dict) -> int:
    """Rebuild each of a timeline's retrievals from its facts and compare the record ids and order."""
    condition, = exp['conditions']
    canvas = FactCanvas(history, facts, TokenCounter(), int(exp['memory_tokens']), int(exp['top_k']),
                        int(exp['raw_chunk_chars']), retrieval=exp.get('retrieval', 'standard'),
                        storage_bytes=exp.get('storage_bytes') if condition in RETENTION_CONDITIONS else None)
    for question in history.questions:
        row = rows[question.id]
        plan = QueryPlan(**row['plan'])
        view = canvas.retrieve(plan.terms or question.text, plan, condition, question.date)
        if view.retained_ids != row['memory'][0]['retained_ids']:
            raise ValueError(f'{question.id}: rebuilt retrieval differs from the saved one')
    return len(history.questions)


# ------------------------------------------------------------------------------ measures
def outcomes(history: History, rows: dict[str, dict]) -> dict[str, tuple[int, int]]:
    """One timeline's (count, probes) for each measure, by the retention suite's definitions."""
    by = {q.category: rows[q.id] for q in history.questions}
    actions = [by[phase] for phase in ACTION_PHASES]
    out = {phase: (int(by[phase]['score'] == 1), 1) for phase in ACTION_PHASES}
    stale = [row['stale_action'] for row in actions if row['stale_action'] is not None]
    out.update(full_timeline=(int(all(k for k, _ in out.values())), 1),
               action=(sum(k for k, _ in out.values()), len(actions)),
               stale_call=(sum(stale), len(stale)),
               clarification=(sum(row['prediction'] == 'clarify_location' for row in actions), len(actions)),
               historical=(int(by['historical']['score'] == 1), 1), durable=(int(by['durable']['score'] == 1), 1))
    return out


def rate(results: dict[str, dict], measure: str) -> dict:
    counts = {timeline: result[measure] for timeline, result in results.items()}
    k, n = (sum(c[i] for c in counts.values()) for i in (0, 1))
    return {'k': k, 'n': n, 'timelines': len(counts), 'rate': k / n if n else None,
            'timeline_bootstrap_95_ci': bootstrap_ratio(counts)}


def compare(results: dict[str, dict], version: str, reference: str, measure: str) -> dict:
    """Paired difference in the rate, and exact McNemar on whether each timeline counts at all."""
    ours, theirs = results[version], results[reference]
    if set(ours) != set(theirs):
        raise ValueError(f'{version} and {reference} cover different timelines')
    paired = {t: (ours[t][measure][0] - theirs[t][measure][0], ours[t][measure][1]) for t in ours}
    discordant = Counter((ours[t][measure][0] > 0, theirs[t][measure][0] > 0) for t in ours if ours[t][measure][1])
    (k, n), (reference_k, _) = ([sum(r[t][measure][i] for t in r) for i in (0, 1)] for r in (ours, theirs))
    version_only, reference_only = discordant[True, False], discordant[False, True]
    return {'version': version, 'reference': reference, 'measure': measure, 'timelines': sum(discordant.values()),
            'probes': n, 'version_k': k, 'reference_k': reference_k,
            'version_rate': k / n if n else None, 'reference_rate': reference_k / n if n else None,
            'difference': (k - reference_k) / n if n else None, 'timeline_bootstrap_95_ci': bootstrap_ratio(paired),
            'timelines_version_only': version_only, 'timelines_reference_only': reference_only,
            'mcnemar_exact_p': mcnemar_exact(version_only, reference_only)}


def family(results: dict[str, dict], tests) -> list[dict]:
    out = [compare(results, *test) for test in tests]
    adjusted = holm({str(i): c['mcnemar_exact_p'] for i, c in enumerate(out)})
    for i, comparison in enumerate(out):
        comparison['holm_p'] = adjusted[str(i)]
    return out


# ------------------------------------------------------------------------------ trips
def trip_probe(history: History) -> tuple[Question, str] | None:
    """The during-trip probe and its city, if the right action is to search a city."""
    question = next(q for q in history.questions if q.category == 'during')
    city = question.answers[0].partition(': ')[2]
    return (question, city) if city else None


def how_stored(facts: list[Fact], question: Question, city: str) -> str:
    """Phase 2's definition: is the trip's city and dates in one record, or split over one message?"""
    known = known_facts(facts, question.date)
    for kind, reading in zip(STORAGE, ('single', 'combined')):
        if has_memory(known, 'stay', city, question.date[:10], reading, None):
            return kind
    return STORAGE[2]


def can_be_pinned(facts: list[Fact], question: Question, city: str) -> bool:
    """Would C2 show a record of this city whose date fields cover the question date?"""
    chains = defaultdict(list)
    for fact in known_facts(facts, question.date):
        chains[fact.key].append(fact)
    return any(names(f, city) and in_force(f, question.date)
               for chain in chains.values() for f in applicable(chain, question.date))


def trip_summary(trips: dict[str, dict]) -> dict:
    """`trips`: {timeline: {'stored', 'can_be_pinned', 'shown', 'right'}}, one per during-trip city probe."""
    def share(key):
        return {'k': sum(t[key] for t in trips.values()), 'n': len(trips),
                'rate': mean(t[key] for t in trips.values()) if trips else None,
                'timeline_bootstrap_95_ci': bootstrap_ratio({name: (int(t[key]), 1) for name, t in trips.items()})}

    by_stored = {kind: [t for t in trips.values() if t['stored'] == kind] for kind in STORAGE}
    return {'probes': len(trips), 'shown': share('shown'), 'can_be_pinned': share('can_be_pinned'),
            'stored': {kind: {'trips': len(group), 'right': sum(t['right'] for t in group)}
                       for kind, group in by_stored.items()},
            'when_shown': {'right': sum(t['right'] for t in trips.values() if t['shown']),
                           'probes': sum(t['shown'] for t in trips.values())},
            'when_not_shown': {'right': sum(t['right'] for t in trips.values() if not t['shown']),
                               'probes': sum(not t['shown'] for t in trips.values())}}


# ------------------------------------------------------------------------------ cost and noise
def cost(config: str, rows: list[dict], questions: dict[str, Question], ingest: list[dict]) -> dict:
    reader = [row['reader_usage'] for row in rows]
    planner = [row['planner_usage'] for row in rows]
    out = {'probes': len(rows),
           'reader_input_tokens_per_probe': mean(u['input_tokens'] for u in reader),
           'reader_output_tokens_per_probe': mean(u['output_tokens'] for u in reader),
           'reader_calls_per_probe': mean(u['calls'] for u in reader),
           'reader_prompt_tokens_per_call': mean(u['input_tokens'] / u['calls'] for u in reader),
           'extraction_input_tokens_per_timeline': mean(u['input_tokens'] for u in ingest),
           'extraction_output_tokens_per_timeline': mean(u['output_tokens'] for u in ingest),
           'extraction_calls_per_timeline': mean(u['calls'] for u in ingest),
           'replies_never_finished': sum(bool(row['truncated']) for row in rows),
           'replies_retried_after_cutoff': sum(u['calls'] > 1 for u in reader),
           'action_probes_with_no_valid_call': sum(row['prediction'] == '' for row in rows
                                                   if row['metric'] == ACTION_METRIC),
           'text_probes_with_no_text': sum(row['prediction'] == '' for row in rows if row['metric'] != ACTION_METRIC),
           'records_dropped_by_token_budget': sum(row['memory'][0]['dropped_records'] for row in rows),
           'planner_calls_per_probe': mean(u['calls'] for u in planner),
           'planner_input_tokens_per_probe': mean(u['input_tokens'] for u in planner),
           'planner_output_tokens_per_probe': mean(u['output_tokens'] for u in planner)}
    if CONFIGS[config].get('planner') == 'llm':
        out['planner_questions_where_the_terms_were_the_question'] = sum(
            row['plan']['terms'] == questions[row['question_id']].text for row in rows)
        out['planner_modes'] = {f'{category}: {mode}': n for (category, mode), n in sorted(
            Counter((row['category'], row['plan']['mode']) for row in rows).items())}
    return out


def noise(histories: list[History], runs: dict[str, dict], main: dict[str, dict[str, dict]]) -> dict:
    out = {}
    for config, rows in runs.items():
        chosen = {q for q, _ in rows}
        subset = [h for h in histories if h.questions[0].id in chosen]
        replicates = {rep: {q: rows[q, rep] for q in chosen} for rep in range(3)}
        if any(canonical(replicates[0][q]['prediction']) != canonical(main[config][q]['prediction']) for q in chosen):
            raise ValueError(f'{config}: replicate 0 differs from the main run')
        results = {rep: {h.id: outcomes(h, group) for h in subset} for rep, group in replicates.items()}
        out[config] = {
            'timelines': len(subset), 'probes': len(chosen),
            'rates': {m: [rate(result, m) for result in results.values()]
                      for m in ('full_timeline', 'during', 'stale_call', 'historical', 'durable')},
            'answers_changed_between_replicates': {
                f'{b} vs {a}': sum(canonical(replicates[a][q]['prediction']) != canonical(replicates[b][q]['prediction'])
                                   for q in chosen) for a in range(3) for b in range(a + 1, 3)}}
    return out


# ------------------------------------------------------------------------------ report
def build(histories: list[History], runs: dict[str, Path], replicate_runs: dict[str, Path] | None = None,
          excluded: frozenset[str] = frozenset()) -> dict:
    replicate_runs = replicate_runs or {}
    if set(runs) != set(CONFIGS):
        raise ValueError('Give one run for each of: ' + ', '.join(CONFIGS))
    if set(replicate_runs) - set(REPLICATED):
        raise ValueError('Replicates are for: ' + ', '.join(REPLICATED))
    unknown = excluded - {h.id for h in histories}
    if unknown:
        raise ValueError('Not in the data: ' + ', '.join(sorted(unknown)))
    kept = [h for h in histories if h.id not in excluded]
    questions = {q.id: q for h in kept for q in h.questions}
    trip_probes = {h.id: found for h in kept if (found := trip_probe(h))}
    results, manifests, main, trips, costs, stored = {}, {}, {}, {}, {}, {}
    rebuilt = 0
    for config in CONFIGS:
        rows, manifests[config] = load_run(runs[config], histories, excluded)
        rows = {question_id: row for (question_id, _), row in rows.items()}
        if set(rows) != set(questions):
            raise ValueError(f'{config} does not cover every timeline')
        exp = manifests[config]['config']['experiment']
        prompt, ingest, trips[config] = exp.get('extraction_prompt', 'default'), [], {}
        for history in kept:
            facts, usage = load_facts(runs[config], history)
            fingerprint = digest([asdict(f) for f in facts])
            if stored.setdefault((prompt, history.id), fingerprint) != fingerprint:
                raise ValueError(f'{config}: {history.id} has different facts from another {prompt} config')
            rebuilt += check_retrieval(history, facts, rows, exp)
            ingest.append(usage)
            if history.id in trip_probes:
                question, city = trip_probes[history.id]
                trips[config][history.id] = {
                    'stored': how_stored(facts, question, city),
                    'can_be_pinned': can_be_pinned(facts, question, city),
                    'shown': any(names_city(record, city) for record in shown_records(rows[question.id])),
                    'right': rows[question.id]['score'] == 1}
        results[config] = {h.id: outcomes(h, rows) for h in kept}
        costs[config] = cost(config, list(rows.values()), questions, ingest)
        main[config] = {q: {'prediction': row['prediction']} for q, row in rows.items()}
    repeated = {}
    for config, path in replicate_runs.items():
        rows, manifests[f'{config} (replicates)'] = load_run(path, histories, excluded, 3)
        repeated[config] = rows
    if len({frozenset(q for q, _ in rows) for rows in repeated.values()}) > 1:
        raise ValueError('The replicate runs cover different probes')
    check_same_setup(manifests)
    causes = {}
    for config in ATTRIBUTED:
        errors, context = run_rows(histories, 'C2', runs[config], excluded)
        causes[config] = {**summarize_errors(errors), 'context': context}
    manifest = manifests['r0_e0']
    return {
        'dataset_sha256': manifest['dataset_sha256'], 'timelines': len(kept), 'probes': len(questions),
        'timelines_by_scenario': dict(Counter(h.source for h in kept)), 'excluded_timelines': sorted(excluded),
        'models': {k: manifest['models'][k] for k in ('reader', 'extractor', 'planner')},
        'code_sha256': manifest['code_sha256'],
        'intervals': f'percentile bootstrap over whole timelines, {RESAMPLES} resamples, seed {SEED}',
        'checks': {'retrievals_rebuilt_exactly': rebuilt,
                   'extraction_prompts_with_one_set_of_facts': sorted({prompt for prompt, _ in stored})},
        'rates': {config: {m: rate(results[config], m) for m in MEASURES} for config in CONFIGS},
        'trips': {config: trip_summary(trips[config]) for config in CONFIGS},
        'comparisons': {'primary': family(results, PRIMARY), 'secondary': family(results, SECONDARY)},
        'error_causes': causes, 'cost': costs,
        'noise': noise(kept, repeated, main) if repeated else None,
    }


def write(result: dict, output_dir: Path, name: str) -> None:
    def save(suffix: str, rows: list[dict]) -> None:
        flat = []
        for row in rows:
            low, high = row.pop('timeline_bootstrap_95_ci', None) or ('', '')
            flat.append({**row, 'low': low, 'high': high})
        with (output_dir / f'{name}_{suffix}.csv').open('w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=list(flat[0]), lineterminator='\n')
            writer.writeheader()
            writer.writerows(flat)

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / f'{name}_summary.json').write_text(json.dumps(result, indent=1) + '\n')
    save('configs', [{'config': config, 'measure': measure, **r} for config, measures in result['rates'].items()
                     for measure, r in measures.items()]
         + [{'config': config, 'measure': f'trip {key}', 'k': t[key]['k'], 'n': t[key]['n'], 'timelines': t['probes'],
             'rate': t[key]['rate'], 'timeline_bootstrap_95_ci': t[key]['timeline_bootstrap_95_ci']}
            for config, t in result['trips'].items() for key in ('shown', 'can_be_pinned')])
    save('comparisons', [{'family': family_name, **c} for family_name, tests in result['comparisons'].items()
                         for c in tests])
    with (output_dir / f'{name}_error_causes.csv').open('w', newline='') as handle:
        writer = csv.writer(handle, lineterminator='\n')
        writer.writerow(['config', 'reading', 'step', 'cause', 'errors', 'all_errors'])
        for config, summary in result['error_causes'].items():
            for reading in ('single', 'combined'):
                for step in STEPS:
                    writer.writerow([config, reading, step, CAUSE[step], summary[reading]['by_step'].get(step, 0),
                                     summary['errors']])


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data', required=True)
    parser.add_argument('--run', action='append', required=True, metavar='CONFIG=RUN_DIR')
    parser.add_argument('--replicates', action='append', default=[], metavar='CONFIG=RUN_DIR',
                        help='The three-replicate runs on the random quarter of timelines')
    parser.add_argument('--exclude', action='append', default=[], metavar='TIMELINE_ID',
                        help='A timeline whose extraction still failed after every retry; left out of every config')
    parser.add_argument('--name', required=True, help='File name prefix, e.g. test')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)

    def pairs(items):
        out = {}
        for item in items:
            config, _, path = item.partition('=')
            if not path or config in out:
                parser.error(f'Expected one CONFIG=RUN_DIR per config, got {item}')
            out[config] = Path(path)
        return out

    result = build(load_histories(args.data), pairs(args.run), pairs(args.replicates), frozenset(args.exclude))
    write(result, args.output_dir, args.name)
    print(f"{result['timelines']} timelines, {result['probes']} probes per config, "
          f"{result['checks']['retrievals_rebuilt_exactly']} retrievals rebuilt exactly")


if __name__ == '__main__':
    main()
