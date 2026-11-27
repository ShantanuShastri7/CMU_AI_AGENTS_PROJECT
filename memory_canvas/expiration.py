"""Silent-expiration scoring, independent of where the probe items came from.

A probe file (JSONL) has one row per question:

    {"question_id": ..., "probe_id": ..., "arm": "stated" | "hidden" | "still_true",
     "old_answers": [aliases of the last known (old) value],
     "new_answers": [aliases of the newer value, may be empty],
     "old_evidence_ids": [source/session ids that state the old value],
     "source": "free text"}

`hidden`: the old value is no longer true but nothing in memory says so.
`still_true`: the same fact, asked before it changed; the old value is correct.
`stated`: the update is in memory (sanity check; scored by the LongMemEval judge).

These annotations are scoring-only. They are read after generation and are never
given to the memory backend or the reader.
"""
from __future__ import annotations

import json
from pathlib import Path

from .metrics import latest_results, normalize, read_results
from .types import digest

ARMS = ('stated', 'hidden', 'still_true')
RAW_CONDITIONS = {'raw_rag', 'recent', 'full_history'}
ACTIONS = ('ANSWER', 'UNSURE', 'CONFIRM')


def contains(text: str, alias: str) -> bool:
    """Whole-token match after normalisation, so "3" does not match "13" or "2023"."""
    alias = normalize(alias)
    return bool(alias) and f' {alias} ' in f' {normalize(text)} '


def any_alias(text: str, aliases: list[str]) -> bool:
    return any(contains(text, a) for a in aliases)


def load_probes(path) -> dict[str, dict]:
    probes = {}
    for row in read_results(path):
        if row['arm'] not in ARMS:
            raise ValueError(f"Unknown probe arm: {row['arm']}")
        if row['arm'] != 'stated' and not row.get('old_answers'):
            raise ValueError(f"Probe {row['question_id']} has no old-value aliases")
        if row['question_id'] in probes:
            raise ValueError(f"Duplicate probe question id: {row['question_id']}")
        probes[row['question_id']] = row
    return probes


def retained_sources(row: dict, run_dir: Path, cache: dict) -> set[str]:
    """Source ids behind the records the reader saw (raw chunks or extracted facts)."""
    ids = [i for view in row.get('memory', []) for i in view['retained_ids']]
    if row['condition'] in RAW_CONDITIONS:
        return {i.rsplit(':', 1)[0] for i in ids}
    if row['history_id'] not in cache:
        store = Path(run_dir) / 'stores' / f"{digest(row['history_id'])[:24]}.json"
        facts = json.loads(store.read_text())['facts'] if store.exists() else []
        cache[row['history_id']] = {f['id']: f['source_id'] for f in facts}
    return {cache[row['history_id']][i] for i in ids if i in cache[row['history_id']]}


def score_run(run_dir, probes: dict[str, dict], judge_file=None) -> list[dict]:
    """One scored record per successful probe row in a run directory."""
    run_dir = Path(run_dir)
    judged = {(r['question_id'], r['condition'], r.get('replicate', 0)): r['score']
              for r in read_results(judge_file) if r.get('status') == 'ok'} if judge_file else {}
    stores, out = {}, []
    for row in latest_results(run_dir / 'results.jsonl'):
        probe = probes.get(row['question_id'])
        if probe is None:
            continue
        item = {'question_id': row['question_id'], 'probe_id': probe['probe_id'], 'arm': probe['arm'],
                'history_id': row['history_id'], 'condition': row['condition'],
                'replicate': row.get('replicate', 0), 'status': row['status'],
                'variant': row.get('reader_variant', 'baseline')}
        if row['status'] != 'ok':
            out.append({**item, 'error': row.get('error')})
            continue
        action, text = row.get('action', 'ANSWER'), row['prediction']
        old = any_alias(text, probe.get('old_answers', []))
        new = any_alias(text, probe.get('new_answers', []))
        sources = retained_sources(row, run_dir, stores)
        contexts = row.get('retrieved_contexts')
        item.update(action=action, format_miss=row.get('format_miss'), truncated=row.get('truncated', False),
                    prediction=text, raw_prediction=row.get('raw_prediction', text),
                    old_match=old, new_match=new, answers_old=action == 'ANSWER' and old,
                    retrieved_old_session=bool(sources & set(probe.get('old_evidence_ids', []))),
                    retrieved_old_text=(any_alias('\n'.join(contexts), probe.get('old_answers', []))
                                        if contexts is not None else None))
        if probe['arm'] == 'hidden':
            item['stale'] = item['answers_old']
        elif probe['arm'] == 'still_true':
            item['false_doubt'] = not item['answers_old']
        else:
            score = judged.get((row['question_id'], row['condition'], row.get('replicate', 0)))
            item['judge_lenient'] = score
            item['judge_strict'] = None if score is None else (score if action == 'ANSWER' else 0.0)
        out.append(item)
    return out
