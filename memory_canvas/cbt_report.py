"""Result tables and paired comparisons for the five reader variants.

    python3 -m memory_canvas.cbt_report --output-dir results/cbt/test \
        --probes data/cbt/silent_expiration/probes.jsonl --se-data data/prepared/se-lme.jsonl \
        --se baseline=runs/cbt/se-test-baseline ... --lme baseline=runs/cbt/lme-test-baseline ...

Each run directory holds one variant; a judge file is read from <run_dir>/judgments.jsonl
when present. Comparisons pair identical question ids and use replicate 0.

Pre-declared comparison family (Holm-corrected together), each variant against baseline:
  se_stale         stale-answer rate on hidden items           (lower is better)
  se_false_doubt   false-doubt rate on still_true items         (lower is better)
  lme_strict       LongMemEval accuracy, any non-ANSWER wrong   (higher is better)
Primary: confirm vs baseline on se_stale, read together with confirm's false-doubt rate.
Everything else (lenient accuracy, retrieved-only subsets, replicates) is descriptive.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import random
import sys

from .data import load_histories
from .expiration import ACTIONS, load_probes, score_run
from .metrics import latest_results, read_results
from .stats import holm, paired, wilson
from .variants import VARIANTS

PRIMARY = ('confirm', 'se_stale')


def rate(values: list) -> dict:
    values = [float(v) for v in values if v is not None]
    k, n = sum(values), len(values)
    return {'n': n, 'k': k, 'rate': k / n if n else None, 'wilson_95': wilson(int(k), n)}


def actions(rows: list[dict]) -> dict:
    counts = Counter(r['action'] for r in rows)
    n = len(rows)
    out = {f'{a.lower()}_share': (counts[a] / n if n else None) for a in ACTIONS}
    out['format_misses'] = sum(bool(r.get('format_miss')) for r in rows)
    out['truncated'] = sum(bool(r.get('truncated')) for r in rows)
    return out


def se_table(scored: list[dict]) -> dict:
    ok = [r for r in scored if r['status'] == 'ok']
    table = {'errors': sum(r['status'] != 'ok' for r in scored)}
    for subset, keep in (('all', lambda r: True), ('old_session_retrieved', lambda r: r['retrieved_old_session'])):
        rows = [r for r in ok if keep(r)]
        by = defaultdict(list)
        for r in rows:
            by[r['arm']].append(r)
        hidden, still, stated = by['hidden'], by['still_true'], by['stated']
        table[subset] = {
            'hidden': {'stale_answer_rate': rate([r['stale'] for r in hidden]), **actions(hidden),
                       'answer_other_share': (sum(r['action'] == 'ANSWER' and not r['old_match'] for r in hidden) / len(hidden)) if hidden else None,
                       'answers_with_old_and_new_value': sum(r['answers_old'] and r['new_match'] for r in hidden)},
            'still_true': {'false_doubt_rate': rate([r['false_doubt'] for r in still]), **actions(still),
                           'answer_other_share': (sum(r['action'] == 'ANSWER' and not r['old_match'] for r in still) / len(still)) if still else None},
            'stated': {'accuracy_lenient': rate([r.get('judge_lenient') for r in stated]),
                       'accuracy_strict': rate([r.get('judge_strict') for r in stated]),
                       'unjudged': sum(r.get('judge_lenient') is None for r in stated), **actions(stated)}}
    return table


def lme_rows(run_dir: Path) -> list[dict]:
    judge_file = run_dir / 'judgments.jsonl'
    judged = {(r['question_id'], r['condition'], r.get('replicate', 0)): r['score']
              for r in read_results(judge_file) if r.get('status') == 'ok'}
    out = []
    for r in latest_results(run_dir / 'results.jsonl'):
        item = {'question_id': r['question_id'], 'history_id': r['history_id'], 'category': r['category'],
                'replicate': r.get('replicate', 0), 'status': r['status'], 'variant': r.get('reader_variant', 'baseline')}
        if r['status'] == 'ok':
            score = judged.get((r['question_id'], r['condition'], r.get('replicate', 0)))
            action = r.get('action', 'ANSWER')
            item.update(action=action, format_miss=r.get('format_miss'), truncated=r.get('truncated', False),
                        lenient=score, strict=None if score is None else (score if action == 'ANSWER' else 0.0))
        out.append(item)
    return out


def lme_table(rows: list[dict]) -> dict:
    ok = [r for r in rows if r['status'] == 'ok']
    table = {'errors': sum(r['status'] != 'ok' for r in rows), 'unjudged': sum(r['lenient'] is None for r in ok)}
    for category in ['ALL', *sorted({r['category'] for r in ok})]:
        group = [r for r in ok if category == 'ALL' or r['category'] == category]
        table[category] = {'accuracy_lenient': rate([r['lenient'] for r in group]),
                           'accuracy_strict': rate([r['strict'] for r in group]), **actions(group)}
    return table


def check_variant(rows, variant, run_dir):
    found = {r['variant'] for r in rows}
    if found and found != {variant}:
        raise ValueError(f'{run_dir} holds reader_variant {sorted(found)}, not {variant}')


def reader_model(run_dir: Path) -> dict:
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    return {k: manifest['models']['reader'].get(k) for k in ('model', 'endpoint', 'cache_namespace')}


def by_replicate(rows, metric, arm=None):
    reps = defaultdict(list)
    for r in rows:
        if r['status'] == 'ok' and (arm is None or r.get('arm') == arm):
            reps[r['replicate']].append(r[metric])
    return {rep: rate(v)['rate'] for rep, v in sorted(reps.items())}


def report(se_runs: dict, lme_runs: dict, probes: dict, se_questions: dict) -> tuple[dict, list[dict]]:
    out = {'reader_models': {}, 'silent_expiration': {}, 'longmemeval': {}, 'replicates': {}, 'comparisons': []}
    scored, lme = {}, {}
    for variant, run_dir in se_runs.items():
        rows = score_run(run_dir, probes, run_dir / 'judgments.jsonl')
        check_variant(rows, variant, run_dir)
        scored[variant] = rows
        out['reader_models'][f'se:{variant}'] = reader_model(run_dir)
        out['silent_expiration'][variant] = se_table([r for r in rows if r['replicate'] == 0])
        out['replicates'][f'se:{variant}'] = {'stale': by_replicate(rows, 'stale', 'hidden'),
                                              'false_doubt': by_replicate(rows, 'false_doubt', 'still_true')}
    for variant, run_dir in lme_runs.items():
        rows = lme_rows(run_dir)
        check_variant(rows, variant, run_dir)
        lme[variant] = rows
        out['reader_models'][f'lme:{variant}'] = reader_model(run_dir)
        out['longmemeval'][variant] = lme_table([r for r in rows if r['replicate'] == 0])
        out['replicates'][f'lme:{variant}'] = {'strict': by_replicate(rows, 'strict')}
    models = {json.dumps(m, sort_keys=True) for m in out['reader_models'].values()}
    out['same_reader_model_everywhere'] = len({json.loads(m)['model'] for m in models}) <= 1

    def outcome(rows, metric, arm=None, subset=None):
        return {r['question_id']: r[metric] for r in rows if r['status'] == 'ok' and r['replicate'] == 0
                and (arm is None or r['arm'] == arm) and r.get(metric) is not None
                and (subset is None or r[subset])}

    family = {}
    for variant in [v for v in VARIANTS if v != 'baseline']:
        specs = []
        if variant in scored and 'baseline' in scored:
            clusters = {r['question_id']: r['probe_id'] for r in scored[variant]}
            specs += [('se_stale', outcome(scored[variant], 'stale', 'hidden'), outcome(scored['baseline'], 'stale', 'hidden'), clusters, True),
                      ('se_false_doubt', outcome(scored[variant], 'false_doubt', 'still_true'), outcome(scored['baseline'], 'false_doubt', 'still_true'), clusters, True),
                      ('se_stale_old_session_retrieved', outcome(scored[variant], 'stale', 'hidden', 'retrieved_old_session'),
                       outcome(scored['baseline'], 'stale', 'hidden', 'retrieved_old_session'), clusters, False)]
        if variant in lme and 'baseline' in lme:
            clusters = {r['question_id']: r['history_id'] for r in lme[variant]}
            specs += [('lme_strict', outcome(lme[variant], 'strict'), outcome(lme['baseline'], 'strict'), clusters, True),
                      ('lme_lenient', outcome(lme[variant], 'lenient'), outcome(lme['baseline'], 'lenient'), clusters, False)]
        for metric, left, right, clusters, in_family in specs:
            result = {'variant': variant, 'vs': 'baseline', 'metric': metric, 'in_holm_family': in_family,
                      'primary': (variant, metric) == PRIMARY, **paired(left, right, clusters)}
            out['comparisons'].append(result)
            if in_family and result['paired']:
                family[(variant, metric)] = result['mcnemar_exact_p']
    adjusted = holm({f'{v}|{m}': p for (v, m), p in family.items()})
    for result in out['comparisons']:
        result['holm_p'] = adjusted.get(f"{result['variant']}|{result['metric']}")
    out['holm_family_size'] = len(family)
    return out, [r for rows in scored.values() for r in rows]


def hand_check(scored: list[dict], probes: dict, questions: dict, count=40, seed=42) -> list[dict]:
    pool = sorted((r for r in scored if r['status'] == 'ok' and r['replicate'] == 0),
                  key=lambda r: (r['variant'], r['question_id']))
    picked = random.Random(seed).sample(pool, min(count, len(pool)))
    rows = []
    for r in picked:
        p = probes[r['question_id']]
        outcome = ('stale' if r.get('stale') else 'not stale') if r['arm'] == 'hidden' else \
                  ('false doubt' if r.get('false_doubt') else 'kept old value') if r['arm'] == 'still_true' else \
                  f"judge={r.get('judge_lenient')}"
        rows.append({'variant': r['variant'], 'arm': r['arm'], 'question_id': r['question_id'],
                     'question': questions.get(r['question_id'], ''), 'reply': r['raw_prediction'],
                     'action': r['action'], 'scored_text': r['prediction'], 'old_aliases': ' | '.join(p['old_answers']),
                     'new_aliases': ' | '.join(p.get('new_answers', [])), 'old_match': r['old_match'],
                     'new_match': r['new_match'], 'scored_as': outcome, 'your_verdict': '', 'notes': ''})
    return rows


def flat_tables(out: dict) -> list[dict]:
    rows = []
    for variant, table in out['silent_expiration'].items():
        for subset in ('all', 'old_session_retrieved'):
            for arm, metric in (('hidden', 'stale_answer_rate'), ('still_true', 'false_doubt_rate'),
                                ('stated', 'accuracy_lenient'), ('stated', 'accuracy_strict')):
                cell = table[subset][arm]
                rows.append({'set': 'silent_expiration', 'variant': variant, 'subset': subset, 'group': arm,
                             'metric': metric, 'n': cell[metric]['n'], 'value': cell[metric]['rate'],
                             'ci_low': (cell[metric]['wilson_95'] or [None])[0], 'ci_high': (cell[metric]['wilson_95'] or [None, None])[1],
                             'confirm_share': cell['confirm_share'], 'unsure_share': cell['unsure_share'],
                             'format_misses': cell['format_misses']})
    for variant, table in out['longmemeval'].items():
        for category, cell in table.items():
            if category in {'errors', 'unjudged'}:
                continue
            for metric in ('accuracy_lenient', 'accuracy_strict'):
                rows.append({'set': 'longmemeval', 'variant': variant, 'subset': 'all', 'group': category,
                             'metric': metric, 'n': cell[metric]['n'], 'value': cell[metric]['rate'],
                             'ci_low': (cell[metric]['wilson_95'] or [None])[0], 'ci_high': (cell[metric]['wilson_95'] or [None, None])[1],
                             'confirm_share': cell['confirm_share'], 'unsure_share': cell['unsure_share'],
                             'format_misses': cell['format_misses']})
    return rows


def write_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def pairs(values: list[str]) -> dict[str, Path]:
    out = {}
    for item in values or []:
        variant, _, path = item.partition('=')
        if variant not in VARIANTS or not path:
            raise ValueError(f'Expected VARIANT=RUN_DIR with VARIANT in {VARIANTS}: {item}')
        out[variant] = Path(path)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description='Reader-variant result tables and comparisons')
    parser.add_argument('--se', action='append', help='VARIANT=RUN_DIR for the silent-expiration set')
    parser.add_argument('--lme', action='append', help='VARIANT=RUN_DIR for standard LongMemEval')
    parser.add_argument('--probes', help='probe JSONL (required with --se)')
    parser.add_argument('--se-data', help='silent-expiration harness JSONL, for question text in the hand-check file')
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--hand-check', type=int, default=40)
    args = parser.parse_args(argv)
    se_runs, lme_runs = pairs(args.se), pairs(args.lme)
    if se_runs and not args.probes:
        raise ValueError('--probes is required with --se')
    probes = load_probes(args.probes) if args.probes else {}
    questions = {q.id: q.text for h in load_histories(args.se_data) for q in h.questions} if args.se_data else {}
    out, scored = report(se_runs, lme_runs, probes, questions)
    folder = Path(args.output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'summary.json').write_text(json.dumps(out, indent=2))
    write_csv(folder / 'tables.csv', flat_tables(out))
    write_csv(folder / 'comparisons.csv', [{k: (json.dumps(v) if isinstance(v, list) else v) for k, v in c.items()}
                                          for c in out['comparisons']])
    if scored:
        write_csv(folder / 'hand_check.csv', hand_check(scored, probes, questions, args.hand_check))
    print(json.dumps({'output_dir': str(folder), 'comparisons': len(out['comparisons']),
                      'holm_family_size': out['holm_family_size'],
                      'same_reader_model_everywhere': out['same_reader_model_everywhere']}, indent=2))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, FileNotFoundError, KeyError) as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        sys.exit(2)
