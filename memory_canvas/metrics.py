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
    # Split on \n only: str.splitlines() also breaks on U+2028 etc. inside JSON strings.
    return [json.loads(x) for x in path.read_text().split('\n') if x.strip()] if path.exists() else []


def latest_results(path):
    return list({(r['question_id'], r['condition'], r.get('replicate', 0)): r for r in read_results(path)}.values())


def summarize(run_dir: str | Path, judge_file=None) -> dict:
    run_dir = Path(run_dir)
    rows = latest_results(run_dir / 'results.jsonl')
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    judgments = {}
    if judge_file:
        judgments = {(r['question_id'], r['condition'], r.get('replicate', 0)): r['score']
                     for r in read_results(judge_file) if r.get('status') == 'ok'}
    groups = defaultdict(list)
    for r in rows:
        r = dict(r)
        if r.get('metric') == 'longmemeval_judge_required':
            r['score'] = judgments.get((r['question_id'], r['condition'], r.get('replicate', 0)))
        for category in ('ALL', r['category']):
            groups[(r['condition'], category)].append(r)
    summaries = []
    for (condition, category), group in sorted(groups.items()):
        ok = [r for r in group if r['status'] == 'ok']
        scores = [r['score'] for r in ok if r.get('score') is not None]
        stale_actions = [r['stale_action'] for r in ok if r.get('stale_action') is not None]
        item = {'condition': condition, 'category': category, 'attempted_records': len(group),
                'successful': len(ok), 'scored': len(scores),
                'accuracy_scored_only': statistics.mean(scores) if scores else None,
                'stale_action_trials': len(stale_actions),
                'stale_action_rate': statistics.mean(stale_actions) if stale_actions else None,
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
                'by_history_accuracy': {}}
        for hid in sorted({r['history_id'] for r in ok}):
            values = [r['score'] for r in ok if r['history_id'] == hid and r.get('score') is not None]
            if values:
                item['by_history_accuracy'][hid] = statistics.mean(values)
        summaries.append(item)
    return {'planned_records': manifest['planned_records'], 'recorded_records': len(rows),
            'successful_records': sum(r['status'] == 'ok' for r in rows),
            'all_planned_successful': sum(r['status'] == 'ok' for r in rows) == manifest['planned_records'],
            'groups': summaries}


def paired_bootstrap(run_dir, left='C2', right='C0', repetitions=2000, seed=42, judge_file=None, *, metric=None):
    rows = latest_results(Path(run_dir) / 'results.jsonl')
    judged = {(r['question_id'], r['condition'], r.get('replicate', 0)): r['score']
              for r in read_results(judge_file) if r.get('status') == 'ok'} if judge_file else {}
    by = defaultdict(dict)
    for r in rows:
        if r['status'] != 'ok' or (metric is not None and r.get('metric') != metric):
            continue
        score = judged.get((r['question_id'], r['condition'], r.get('replicate', 0)), r.get('score'))
        if score is not None:
            by[(r['history_id'], r['question_id'], r.get('replicate', 0))][r['condition']] = score
    clusters = defaultdict(list)
    for (hid, _, _), values in by.items():
        if left in values and right in values:
            clusters[hid].append(values[left] - values[right])
    if not clusters:
        return {'left': left, 'right': right, 'paired_questions': 0, 'histories': 0}
    return {'left': left, 'right': right, 'paired_questions': sum(map(len, clusters.values())),
            'histories': len(clusters), **cluster_bootstrap(clusters, repetitions, seed),
            'caution': 'Few independent histories yield weak uncertainty estimates; inspect per-history scores.'}


def cluster_bootstrap(clusters: dict, repetitions=2000, seed=42) -> dict:
    """Mean paired difference and a percentile CI from resampling whole clusters (histories)."""
    ids = sorted(clusters)
    rng = random.Random(seed)
    estimates = sorted(statistics.mean(d for hid in rng.choices(ids, k=len(ids)) for d in clusters[hid])
                       for _ in range(repetitions))
    return {'mean_difference': statistics.mean(d for values in clusters.values() for d in values),
            'cluster_bootstrap_95_ci': [estimates[int(.025 * repetitions)], estimates[min(repetitions-1, int(.975 * repetitions))]]}
