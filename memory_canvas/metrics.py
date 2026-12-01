from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import re
import statistics
import string


def normalize(text: str) -> str:
    text = text.lower().translate(str.maketrans('', '', string.punctuation))
    return ' '.join(re.sub(r'\b(a|an|the)\b', ' ', text).split())


def lexical(prediction: str, answers: list[str]) -> dict:
    """MAB normalization/max-over-references semantics; no generated-answer parsing.

    Verified against upstream utils/eval_other_utils.py. This is a local scorer,
    not a claim that the whole upstream prompting/evaluation pipeline is reproduced.
    """
    if not answers:
        return {'substring_exact_match': None, 'exact_match': None, 'f1': None}
    pred = normalize(prediction)
    def f1(ref):
        if (pred in {'yes', 'no', 'noanswer'} or ref in {'yes', 'no', 'noanswer'}) and pred != ref:
            return 0.0
        overlap = sum((Counter(pred.split()) & Counter(ref.split())).values())
        return 2 * overlap / (len(pred.split()) + len(ref.split())) if overlap else 0.0
    refs = [normalize(x) for x in answers]
    return {'substring_exact_match': float(any(x in pred for x in refs)),
            'exact_match': float(pred in refs), 'f1': max(f1(x) for x in refs)}


def read_results(path):
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]


def latest_results(path):
    return list({(r['question_id'], r['condition'], r.get('replicate', 0)): r for r in read_results(path)}.values())


def summarize(run_dir: str | Path, judge_file=None) -> dict:
    run_dir = Path(run_dir)
    rows = latest_results(run_dir / 'results.jsonl')
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    accounting = manifest.get('context_accounting', {})
    question_contexts = accounting.get('question_context_ids', {})
    judgments = {}
    if judge_file:
        judgments = {(r['question_id'], r['condition'], r.get('replicate', 0)): r['score']
                     for r in read_results(judge_file) if r.get('status') == 'ok'}
    groups = defaultdict(list)
    scored_records = 0
    for r in rows:
        r = dict(r)
        r['context_id'] = r.get('context_id', question_contexts.get(r['question_id'], r['history_id']))
        if r.get('metric') == 'longmemeval_judge_required':
            r['score'] = judgments.get((r['question_id'], r['condition'], r.get('replicate', 0)))
        scored_records += int(r['status'] == 'ok' and r.get('score') is not None)
        for category in ('ALL', r['category']):
            groups[(r['condition'], category)].append(r)
    summaries = []
    for (condition, category), group in sorted(groups.items()):
        ok = [r for r in group if r['status'] == 'ok']
        scores = [r['score'] for r in ok if r.get('score') is not None]
        item = {'condition': condition, 'category': category, 'attempted_records': len(group),
                'successful': len(ok), 'scored': len(scores),
                'accuracy_scored_only': statistics.mean(scores) if scores else None,
                'mean_reader_input_tokens': statistics.mean(r['reader_usage']['input_tokens'] for r in ok) if ok else None,
                'mean_reader_output_tokens': statistics.mean(r['reader_usage']['output_tokens'] for r in ok) if ok else None,
                'mean_amortized_system_input_tokens': statistics.mean(r['amortized_system_usage']['input_tokens'] for r in ok) if ok else None,
                'mean_amortized_system_output_tokens': statistics.mean(r['amortized_system_usage']['output_tokens'] for r in ok) if ok else None,
                'usage_estimated_records': sum(bool(r['reader_usage']['estimated_calls']) for r in ok),
                'mean_exact_match_diagnostic': statistics.mean(r['lexical']['exact_match'] for r in ok) if ok else None,
                'mean_f1_diagnostic': statistics.mean(r['lexical']['f1'] for r in ok) if ok else None,
                'truncated_answers': sum(r.get('truncated', False) for r in ok),
                'mean_logical_store_bytes': statistics.mean(r['memory'][-1]['stored_bytes'] for r in ok if r['memory']) if any(r['memory'] for r in ok) else None,
                'mean_dropped_memory_records': statistics.mean(sum(v['dropped_records'] for v in r['memory']) for r in ok) if ok else None,
                'mean_stored_source_excerpt_records': statistics.mean(r['memory'][-1].get('stored_source_excerpt_records', 0) for r in ok if r['memory']) if any(r['memory'] for r in ok) else None,
                'mean_retained_source_excerpt_records': statistics.mean(sum(v.get('retained_source_excerpt_records', 0) for v in r['memory']) for r in ok) if ok else None,
                'mean_source_excerpt_fraction_characters': statistics.mean(r['extraction_quality']['source_excerpt_fraction_characters'] for r in ok if r.get('extraction_quality')) if any(r.get('extraction_quality') for r in ok) else None,
                'contexts': len({r['context_id'] for r in group}),
                'by_history_accuracy': {}, 'by_context_accuracy': {}}
        for hid in sorted({r['history_id'] for r in ok}):
            values = [r['score'] for r in ok if r['history_id'] == hid and r.get('score') is not None]
            if values:
                item['by_history_accuracy'][hid] = statistics.mean(values)
        for context_id in sorted({r['context_id'] for r in ok}):
            values = [r['score'] for r in ok if r['context_id'] == context_id and r.get('score') is not None]
            if values:
                item['by_context_accuracy'][context_id] = statistics.mean(values)
        summaries.append(item)
    return {'planned_records': manifest['planned_records'], 'recorded_records': len(rows),
            'scored_records': scored_records, 'all_planned_scored': scored_records == manifest['planned_records'],
            'successful_records': sum(r['status'] == 'ok' for r in rows),
            'all_planned_successful': sum(r['status'] == 'ok' for r in rows) == manifest['planned_records'],
            'unique_contexts': len(accounting['context_groups']) if accounting else None,
            'unique_ingestion_streams': len(accounting['ingestion_groups']) if accounting else None,
            'accounting_version': accounting.get('version', 'legacy_history_accounting'),
            'groups': summaries}


def paired_bootstrap(run_dir, left='C2', right='C0', repetitions=2000, seed=42, judge_file=None):
    rows = latest_results(Path(run_dir) / 'results.jsonl')
    manifest = json.loads((Path(run_dir) / 'manifest.json').read_text())
    question_contexts = manifest.get('context_accounting', {}).get('question_context_ids', {})
    judged = {(r['question_id'], r['condition'], r.get('replicate', 0)): r['score']
              for r in read_results(judge_file) if r.get('status') == 'ok'} if judge_file else {}
    by = defaultdict(dict)
    paired_histories = set()
    legacy = False
    for r in rows:
        if r['status'] != 'ok':
            continue
        score = judged.get((r['question_id'], r['condition'], r.get('replicate', 0)), r.get('score'))
        if score is not None:
            context_id = r.get('context_id', question_contexts.get(r['question_id']))
            if context_id is None:
                context_id = r['history_id']
                legacy = True
            by[(context_id, r['question_id'], r.get('replicate', 0))][r['condition']] = (score, r['history_id'])
    clusters = defaultdict(list)
    for (context_id, _, _), values in by.items():
        if left in values and right in values:
            clusters[context_id].append(values[left][0] - values[right][0])
            paired_histories.update([values[left][1], values[right][1]])
    if not clusters:
        return {'left': left, 'right': right, 'paired_questions': 0, 'histories': 0, 'contexts': 0}
    ids = sorted(clusters)
    result = {'left': left, 'right': right, 'paired_questions': sum(map(len, clusters.values())),
              'histories': len(paired_histories), 'contexts': len(ids),
              'cluster_unit': 'history_id_fallback' if legacy else 'exact_dated_context',
              'mean_difference': statistics.mean(d for values in clusters.values() for d in values),
              'cluster_bootstrap_95_ci': None}
    if legacy or len(ids) < 2:
        result['caution'] = ('Legacy run lacks exact-context IDs; recompute context grouping before reporting uncertainty.'
                             if legacy else 'Only one distinct context; a context-bootstrap interval is not estimable.')
        return result
    if repetitions < 1:
        raise ValueError('Bootstrap repetitions must be positive')
    rng = random.Random(seed)
    estimates = sorted(statistics.mean(d for hid in rng.choices(ids, k=len(ids)) for d in clusters[hid])
                       for _ in range(repetitions))
    result.update(cluster_bootstrap_95_ci=[estimates[int(.025 * repetitions)], estimates[min(repetitions-1, int(.975 * repetitions))]],
                  caution='Few distinct contexts yield weak uncertainty estimates; inspect per-context scores.')
    return result
