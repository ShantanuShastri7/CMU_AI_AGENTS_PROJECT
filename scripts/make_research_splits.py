"""Freeze development/test selections. No inference, no model input/output access.

FactConsolidation questions share a few contexts: split question IDs while
retaining each complete history. LongMemEval uses disjoint complete histories.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from memory_canvas.data import load_histories, select
from memory_canvas.types import digest


def manifest(histories, chosen, seed, policy):
    return {'dataset_sha256': digest([h.to_dict() for h in histories]), 'seed': seed,
            'history_ids': [h.id for h in chosen], 'question_ids': [q.id for h in chosen for q in h.questions],
            'category_counts': dict(Counter(q.category for h in chosen for q in h.questions)),
            'split_policy': policy}


def build_splits(path, dev_count, test_count, seed, history_disjoint):
    if min(dev_count, test_count) < 1:
        raise ValueError('Split sizes must be positive')
    histories = load_histories(path)
    dev = select(histories, limit=dev_count, seed=seed)
    dev_qids = {q.id for h in dev for q in h.questions}
    dev_hids = {h.id for h in dev}
    dev_text = {' '.join(q.text.casefold().split()) for h in dev for q in h.questions}
    if history_disjoint:
        eligible = [h for h in histories if h.id not in dev_hids]
    else:
        remaining_ids = {q.id for h in histories for q in h.questions
                         if q.id not in dev_qids and ' '.join(q.text.casefold().split()) not in dev_text}
        eligible = select(histories, ids=remaining_ids)
    eligible = select(eligible, ids={q.id for h in eligible for q in h.questions
                                    if ' '.join(q.text.casefold().split()) not in dev_text})
    test = select(eligible, limit=test_count, seed=seed + 1)
    if sum(len(h.questions) for h in dev) != dev_count or sum(len(h.questions) for h in test) != test_count:
        raise ValueError('Insufficient eligible questions for requested splits; reduce counts explicitly')
    if dev_qids & {q.id for h in test for q in h.questions}:
        raise ValueError('Development/test question overlap')
    # Do not accept the same exact question under a different benchmark ID.
    test_text = {' '.join(q.text.casefold().split()) for h in test for q in h.questions}
    if dev_text & test_text:
        raise ValueError('Duplicate question text across splits; inspect duplicates before freezing the dataset')
    policy = ('disjoint_histories' if history_disjoint else
              'disjoint_questions_shared_full_histories; inference-only memory construction, no answer-label ingestion')
    return manifest(histories, dev, seed, policy), manifest(histories, test, seed + 1, policy)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--facts', default='data/prepared/fact6k.jsonl')
    p.add_argument('--lme', default='data/prepared/lme-s.jsonl')
    p.add_argument('--facts-dev', type=int, default=10)
    p.add_argument('--facts-test', type=int, default=100)
    p.add_argument('--lme-dev', type=int, default=6)
    p.add_argument('--lme-test', type=int, default=50)
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--output-dir', default='data/prepared/selections')
    args = p.parse_args(argv)
    selections = {}
    for name, path, dev_n, test_n, disjoint in (
        ('facts', args.facts, args.facts_dev, args.facts_test, False),
        ('lme', args.lme, args.lme_dev, args.lme_test, True)):
        dev, test = build_splits(path, dev_n, test_n, args.seed, disjoint)
        selections[f'{name}-dev.json'] = dev
        selections[f'{name}-test.json'] = test
    directory = Path(args.output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    # Validate every existing selection before writing anything; never silently
    # overwrite a frozen evaluation selection with different IDs/settings.
    for filename, value in selections.items():
        path = directory / filename
        if path.exists() and json.loads(path.read_text()) != value:
            raise ValueError(f'{path} differs from frozen selection. Use another --output-dir.')
    for filename, value in selections.items():
        path = directory / filename
        path.write_text(json.dumps(value, indent=2))
        print(f'{path}: {len(value["question_ids"])} questions, {len(value["history_ids"])} histories; {value["split_policy"]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
