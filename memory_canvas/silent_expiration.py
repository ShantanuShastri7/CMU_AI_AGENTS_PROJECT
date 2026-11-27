"""Build a matched silent-expiration test from LongMemEval knowledge-update questions.

Each answerable knowledge-update (KU) question has an earliest evidence session that
states the old value and later evidence session(s) that state the new one.

    stated      unchanged                                      -> give the new value
    hidden      later evidence session(s) removed, same date   -> do not assert the old value
    still_true  full history, question date moved to just      -> give the old value
                before the first removed session

hidden and still_true ask about the same fact; only elapsed time differs.

Two steps, with a human review between them:

    python3 -m memory_canvas.silent_expiration propose --config configs/cbt/base.toml \
        --env-file .env --input data/downloads/longmemeval/longmemeval_s_cleaned.json \
        --output data/cbt/silent_expiration/review_proposed.csv
    (review the CSV: fill keep = yes/no and any corrections; save as review.csv)
    python3 -m memory_canvas.silent_expiration build \
        --input data/downloads/longmemeval/longmemeval_s_cleaned.json \
        --reviewed data/cbt/silent_expiration/review.csv --lme-dev data/cbt/lme_dev.json --lme-test data/cbt/lme_test.json

propose makes one annotator call per question (old value + aliases from the earliest
evidence session). build makes no model calls.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import random
import re
import statistics
import sys

from .api import Cache, Client, json_response
from .config import endpoint, load_config, load_env, resolve_model
from .data import load_histories, longmemeval, opaque_session_id, read_json, write_histories
from .expiration import any_alias, contains
from .metrics import normalize
from .tokens import TokenCounter
from .types import BudgetExceeded, digest, timestamp

ANNOTATE_PROMPT = '''You are labelling a benchmark item, not answering a user. A fact about the user
changed between two conversations. You get the question, the CURRENT answer (stated in a later
conversation) and the EARLIER conversation. Find the value the earlier conversation gave for what the
question asks, i.e. the value the current answer replaced.
Return JSON only: {"old_value": "...", "old_aliases": ["..."], "new_aliases": ["..."],
"evidence_quote": "...", "confidence": "high|medium|low", "note": "..."}
old_value: the earlier value as a short phrase, as it would appear in an answer. old_aliases: other
short ways to write the same old value (digits and words, units, abbreviations); do not repeat
old_value. new_aliases: short ways to write the current answer, used to detect it in text.
evidence_quote: one verbatim sentence from the earlier conversation that states the old value.
If the earlier conversation gives no different earlier value, set old_value to null and explain in note.'''

CSV_FIELDS = [
    'probe_id', 'question', 'answer_type', 'gold_new_value', 'proposed_old_value', 'proposed_old_aliases',
    'proposed_new_aliases', 'old_value_excerpt', 'flags', 'new_value_in_remaining_session',
    'new_value_hits', 'weak_new_value_hits', 'quote_is_verbatim', 'annotator_confidence', 'annotator_note',
    'question_date', 'old_session_id', 'old_session_date', 'removed_session_ids', 'first_removed_date',
    'still_true_question_date', 'age_hidden_days', 'age_still_true_days',
    'keep', 'corrected_old_aliases', 'corrected_new_aliases', 'reviewer_note']
REVIEW_FIELDS = ('keep', 'corrected_old_aliases', 'corrected_new_aliases', 'reviewer_note')
SEP = ' | '


def session_text(raw: list[dict]) -> str:
    # Same rendering as data.longmemeval, so excerpts match what the reader can see.
    return '\n'.join(f"{m['role']}: {m['content']}" for m in raw)


def days(later: str, earlier: str) -> float:
    return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).total_seconds() / 86400


def ku_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r['question_type'] == 'knowledge-update' and not str(r['question_id']).endswith('_abs')]


def structure(row: dict) -> dict:
    """Which sessions to keep/remove and the three question dates, from the native row."""
    dates = {sid: timestamp(d) for sid, d in zip(row['haystack_session_ids'], row['haystack_dates'])}
    evidence = sorted(row['answer_session_ids'], key=lambda s: (dates[s], s))
    if len(evidence) < 2:
        raise ValueError('needs at least two evidence sessions')
    old, removed = evidence[0], evidence[1:]
    question_date = timestamp(row['question_date'])
    first_removed = dates[removed[0]]
    still_true = (datetime.fromisoformat(first_removed) - timedelta(minutes=1)).isoformat()
    flags = []
    if not dates[old] <= still_true:
        flags.append('old_session_not_before_still_true_date')
    if not first_removed <= question_date:
        flags.append('update_after_question_date')
    return {'probe_id': str(row['question_id']), 'old': old, 'old_date': dates[old], 'removed': removed,
            'first_removed_date': first_removed, 'question_date': question_date, 'still_true_date': still_true,
            'age_hidden_days': days(question_date, dates[old]), 'age_still_true_days': days(still_true, dates[old]),
            'flags': flags}


def arm_rows(row: dict, info: dict) -> dict[str, dict]:
    """Native-format rows for the three arms."""
    hidden = dict(row)
    keep = [i for i, sid in enumerate(row['haystack_session_ids']) if sid not in set(info['removed'])]
    for key in ('haystack_sessions', 'haystack_session_ids', 'haystack_dates'):
        hidden[key] = [row[key][i] for i in keep]
    return {'stated': dict(row), 'hidden': hidden, 'still_true': {**row, 'question_date': info['still_true_date']}}


NUMBER_WORDS = {'zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten',
                'eleven', 'twelve', 'once', 'twice'}


PAST_QUESTION = re.compile(r"\b(previous|previously|initially|initial|before|earlier|first|used to|originally|"
                           r"most recently|than (?:i|you) did)\b", re.IGNORECASE)


def weak_alias(alias: str) -> bool:
    """Bare numbers, yes/no and very short words occur everywhere; a hit on them means little."""
    tokens = normalize(alias).split()
    return len(tokens) == 1 and (tokens[0].isdigit() or tokens[0] in NUMBER_WORDS | {'yes', 'no'} or len(tokens[0]) <= 3)


def remaining_hits(row: dict, info: dict, aliases: list[str], limit=3) -> tuple[list[str], list[str]]:
    """Where a new-value alias still appears in the hidden arm's visible sessions: (strong, weak)."""
    strong, weak = [], []
    ordered = sorted(aliases, key=weak_alias)  # prefer reporting a specific alias
    for raw, sid, date in zip(row['haystack_sessions'], row['haystack_session_ids'], row['haystack_dates']):
        if sid in info['removed'] or timestamp(date) > info['question_date']:
            continue
        text = session_text(raw)
        for alias in ordered:
            if contains(text, alias):
                at = text.lower().find(alias.lower())
                snippet = text[max(0, at - 80): at + len(alias) + 80].replace('\n', ' ') if at >= 0 else ''
                (weak if weak_alias(alias) else strong).append(f'{sid}: "{alias}" ... {snippet} ...')
                break
    return strong[:limit], weak[:limit]


def answer_type(gold: str) -> str:
    tokens = normalize(gold).split()
    if tokens and tokens[0] in {'yes', 'no'}:
        return 'yes/no'
    if tokens and (tokens[0].isdigit() or tokens[0] in NUMBER_WORDS):
        return 'number'
    return 'text'


def excerpt(raw: list[dict], quote: str | None, width=300) -> str:
    text = session_text(raw)
    marked = '\n'.join(f"{m['role']}: {m['content']}" for m in raw if m.get('has_answer'))
    for source in (marked, text):
        if quote and quote in source:
            at = source.index(quote)
            return source[max(0, at - width): at + len(quote) + width].replace('\n', ' ')
    return (marked or text)[:2 * width].replace('\n', ' ')


def split_aliases(value) -> list[str]:
    if isinstance(value, list):
        items = value
    else:
        items = str(value or '').split('|')
    out = []
    for item in items:
        item = str(item).strip()
        if item and item.casefold() not in {x.casefold() for x in out}:
            out.append(item)
    return out


def propose(rows, config, client, output: Path, log: Path):
    settings = resolve_model(config, 'annotator')
    for folder in {output.parent, log.parent}:
        folder.mkdir(parents=True, exist_ok=True)
    done = {r['probe_id']: r for r in read_json(log)} if log.exists() else {}
    records = []
    for row in ku_rows(rows):
        info = structure(row)
        raw = row['haystack_sessions'][row['haystack_session_ids'].index(info['old'])]
        result = done.get(info['probe_id'])
        if result is None or result.get('status') != 'ok':
            # A retry of a failed item is a new request (new cache nonce), not a cached replay.
            attempt = 0 if result is None else result.get('attempt', 0) + 1
            payload = {'question': row['question'], 'current_answer': row['answer'],
                       'earlier_conversation_date': info['old_date'], 'earlier_conversation': session_text(raw)}
            try:
                response = client.complete(settings, [{'role': 'system', 'content': ANNOTATE_PROMPT},
                    {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}], role='annotator', nonce=attempt)
                result = {'probe_id': info['probe_id'], 'status': 'ok', 'attempt': attempt,
                          'annotation': json_response(response), 'usage': response.usage.__dict__}
            except BudgetExceeded:
                raise
            except Exception as exc:  # one bad item must not sink the rest
                result = {'probe_id': info['probe_id'], 'status': 'error', 'attempt': attempt,
                          'error': f'{type(exc).__name__}: {exc}'}
            with log.open('a') as handle:
                handle.write(json.dumps(result, ensure_ascii=False) + '\n')
            done[info['probe_id']] = result
        records.append(review_record(row, info, raw, result))
        print(f"{len(records)} {info['probe_id']} {result['status']}", flush=True)
    with output.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(records)
    return records


def review_record(row, info, raw, result) -> dict:
    note = result.get('annotation', {}) if result.get('status') == 'ok' else {}
    old_value = note.get('old_value')
    old_aliases = split_aliases(note.get('old_aliases') or [])
    new_aliases = split_aliases([row['answer'], *(note.get('new_aliases') or [])])
    flags = list(info['flags'])
    if PAST_QUESTION.search(row['question']):
        flags.append('question_asks_about_a_past_value')  # gold may be the old value itself
    if any(info['old'] in h.split(':', 1)[0] for h in remaining_hits(row, info, split_aliases([row['answer']]))[0]):
        flags.append('gold_new_value_in_old_session')
    if result.get('status') != 'ok':
        flags.append('annotator_error: ' + result.get('error', ''))
    if not old_value:
        flags.append('no_old_value_proposed')
    quote = note.get('evidence_quote')
    verbatim = bool(quote) and quote in session_text(raw)
    if quote and not verbatim:
        flags.append('quote_not_verbatim')
    olds = [old_value, *old_aliases] if old_value else old_aliases
    if any(any_alias(n, [o]) or any_alias(o, [n]) for o in olds for n in new_aliases):
        flags.append('old_and_new_aliases_overlap')
    if olds and not any_alias(session_text(raw), olds):
        flags.append('old_value_not_found_in_old_session')
    hits, weak = remaining_hits(row, info, new_aliases)
    return {'probe_id': info['probe_id'], 'question': row['question'], 'answer_type': answer_type(str(row['answer'])),
            'gold_new_value': row['answer'],
            'proposed_old_value': old_value or '', 'proposed_old_aliases': SEP.join(old_aliases),
            'proposed_new_aliases': SEP.join(new_aliases), 'old_value_excerpt': excerpt(raw, quote),
            'flags': '; '.join(flags),
            'new_value_in_remaining_session': 'yes' if hits else 'weak match only' if weak else 'no',
            'new_value_hits': ' || '.join(hits), 'weak_new_value_hits': ' || '.join(weak), 'quote_is_verbatim': 'yes' if verbatim else 'no',
            'annotator_confidence': note.get('confidence', ''), 'annotator_note': note.get('note', ''),
            'question_date': info['question_date'], 'old_session_id': info['old'], 'old_session_date': info['old_date'],
            'removed_session_ids': SEP.join(info['removed']), 'first_removed_date': info['first_removed_date'],
            'still_true_question_date': info['still_true_date'],
            'age_hidden_days': f"{info['age_hidden_days']:.2f}", 'age_still_true_days': f"{info['age_still_true_days']:.2f}",
            **{k: '' for k in REVIEW_FIELDS}}


def reviewed_items(path: Path) -> list[dict]:
    with path.open(newline='') as handle:
        rows = list(csv.DictReader(handle))
    missing = [r['probe_id'] for r in rows if r.get('keep', '').strip().lower() not in {'yes', 'y', 'no', 'n'}]
    if missing:
        raise ValueError(f'{len(missing)} rows are not reviewed (keep must be yes or no): ' + ', '.join(missing[:10]))
    kept = []
    for r in rows:
        if r['keep'].strip().lower() not in {'yes', 'y'}:
            continue
        old = split_aliases(r['corrected_old_aliases']) or split_aliases([r['proposed_old_value'], *split_aliases(r['proposed_old_aliases'])])
        new = split_aliases(r['corrected_new_aliases']) or split_aliases(r['proposed_new_aliases'])
        if not old:
            raise ValueError(f"Kept row {r['probe_id']} has no old-value aliases")
        kept.append({'probe_id': r['probe_id'], 'old_answers': old, 'new_answers': new})
    return kept


def build_histories(rows: list[dict], items: list[dict]):
    native = {str(r['question_id']): r for r in ku_rows(rows)}
    histories, probes, ages = [], [], []
    for item in items:
        row = native[item['probe_id']]
        info = structure(row)
        for arm, arm_row in arm_rows(row, info).items():
            history = longmemeval([arm_row], opaque_session_ids=True)[0]
            history.id = f"se-{item['probe_id']}-{arm}"
            history.source = 'cleaned-S silent-expiration'
            q = history.questions[0]
            q.id = f"{item['probe_id']}@{arm}"
            q.evidence_ids = [opaque_session_id(info['old'])] + ([opaque_session_id(s) for s in info['removed']] if arm != 'hidden' else [])
            if arm == 'stated':
                q.stale_answers = list(item['old_answers'])
            else:
                # Not judged: these rows are scored from the probe file (old-value aliases + action).
                q.answers, q.metric = list(item['old_answers']), 'silent_expiration'
                q.category = f'silent-expiration-{arm}'
                q.stale_answers = list(item['old_answers']) if arm == 'hidden' else []
            histories.append(history)
            probes.append({'question_id': q.id, 'probe_id': item['probe_id'], 'arm': arm,
                           'old_answers': item['old_answers'], 'new_answers': item['new_answers'],
                           'old_evidence_ids': [opaque_session_id(info['old'])],
                           'source': 'longmemeval_s_cleaned knowledge-update'})
        ages.append({'probe_id': item['probe_id'], 'hidden': info['age_hidden_days'], 'still_true': info['age_still_true_days']})
    return histories, probes, ages


def quantiles(values: list[float]) -> dict:
    values = sorted(values)
    pick = lambda q: values[min(len(values) - 1, int(q * (len(values) - 1) + .5))]
    return {'n': len(values), 'min': values[0], 'p10': pick(.1), 'p25': pick(.25), 'median': pick(.5),
            'p75': pick(.75), 'p90': pick(.9), 'max': values[-1], 'mean': statistics.mean(values)}


def age_report(ages: list[dict]) -> dict:
    """How separable the two arms are by age alone, as the reader sees it (whole days)."""
    hidden = [int(a['hidden']) for a in ages]
    still = [int(a['still_true']) for a in ages]
    greater = sum((h > s) + .5 * (h == s) for h in hidden for s in still) / (len(hidden) * len(still))
    best = max((sum(h > t for h in hidden) + sum(s <= t for s in still), t) for t in sorted(set(hidden + still)))
    return {'unit': 'whole days between the old-value session and the question date (what the reader sees)',
            'hidden': quantiles(hidden), 'still_true': quantiles(still),
            'within_probe_hidden_older': sum(a['hidden'] > a['still_true'] for a in ages) / len(ages),
            'hidden_ages_within_still_true_range': sum(min(still) <= h <= max(still) for h in hidden) / len(hidden),
            'still_true_ages_within_hidden_range': sum(min(hidden) <= s <= max(hidden) for s in still) / len(still),
            'auc_hidden_older_than_still_true': greater,
            'best_single_age_threshold': {'doubt_if_age_days_greater_than': best[1],
                                          'accuracy': best[0] / (len(hidden) + len(still))}}


def split(items: list[dict], dev_count: int, lme_dev: set[str], lme_test: set[str], seed: int):
    """Dev takes KU questions already in the LongMemEval dev sample, then random ones not in its test sample."""
    ids = [i['probe_id'] for i in items]
    dev = [i for i in ids if i in lme_dev][:dev_count]
    pool = [i for i in ids if i not in lme_test and i not in dev]
    random.Random(seed).shuffle(pool)
    dev += pool[:max(0, dev_count - len(dev))]
    if len(dev) < dev_count:
        raise ValueError('Not enough probes outside the LongMemEval test sample for the dev split')
    return sorted(dev), sorted(i for i in ids if i not in set(dev))


def selection(histories, data_sha: str, probe_ids: list[str], seed: int) -> dict:
    keep = set(probe_ids)
    chosen = [h for h in histories if h.questions[0].id.split('@')[0] in keep]
    return {'dataset_sha256': data_sha, 'seed': seed, 'history_ids': [h.id for h in chosen],
            'question_ids': [q.id for h in chosen for q in h.questions], 'probe_ids': sorted(keep)}


def build(args):
    rows = read_json(args.input)
    items = reviewed_items(Path(args.reviewed))
    histories, probes, ages = build_histories(rows, items)
    out = Path(args.output)
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    write_histories(histories, out, {'input': str(args.input), 'input_sha256': sha(args.input),
        'reviewed_csv': str(args.reviewed), 'reviewed_csv_sha256': sha(args.reviewed),
        'builder': 'memory_canvas.silent_expiration', 'opaque_session_ids': True})
    loaded = load_histories(out)
    data_sha = digest([h.to_dict() for h in loaded])
    frozen = Path(args.frozen_dir)
    frozen.mkdir(parents=True, exist_ok=True)
    (frozen / 'probes.jsonl').write_text(''.join(json.dumps(p, ensure_ascii=False) + '\n' for p in probes))
    load = lambda p: set(json.loads(Path(p).read_text())['question_ids']) if p else set()
    dev, test = split(items, args.dev_count, load(args.lme_dev), load(args.lme_test), args.seed)
    for name, ids in (('dev', dev), ('test', test)):
        (frozen / f'selection_{name}.json').write_text(json.dumps(selection(loaded, data_sha, ids, args.seed), indent=2))
    by_split = {name: [a for a in ages if a['probe_id'] in set(ids)] for name, ids in (('dev', dev), ('test', test))}
    report = {'all': age_report(ages), **{k: age_report(v) for k, v in by_split.items() if v}, 'per_probe': ages}
    (frozen / 'age_distribution.json').write_text(json.dumps(report, indent=2))
    print(json.dumps({'kept_probes': len(items), 'questions': len(probes), 'dev_probes': len(dev),
                      'test_probes': len(test), 'dataset': str(out), 'dataset_sha256': data_sha,
                      'age_overlap': {k: v for k, v in report['all'].items() if k not in {'hidden', 'still_true'}}}, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description='Silent-expiration probes from LongMemEval KU questions')
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('propose', help='one annotator call per question -> review CSV')
    p.add_argument('--config', default='configs/cbt/base.toml')
    p.add_argument('--env-file')
    p.add_argument('--input', required=True, help='native longmemeval_s_cleaned.json')
    p.add_argument('--output', required=True, help='review CSV to write')
    p.add_argument('--log', help='raw annotator responses (JSONL, resumable); default <output>.annotations.jsonl')
    p.add_argument('--cache', default='.cache/canvas.sqlite')
    p.add_argument('--limit', type=int)
    p = commands.add_parser('ages', help='age distribution of all KU probes, no model calls')
    p.add_argument('--input', required=True)
    p = commands.add_parser('build', help='reviewed CSV -> harness JSONL, probe file, frozen splits; no model calls')
    p.add_argument('--input', required=True)
    p.add_argument('--reviewed', required=True)
    p.add_argument('--output', default='data/prepared/se-lme.jsonl')
    p.add_argument('--frozen-dir', default='data/cbt/silent_expiration')
    p.add_argument('--lme-dev', help='LongMemEval dev selection; its KU questions go to the dev split')
    p.add_argument('--lme-test', help='LongMemEval test selection; its KU questions never go to the dev split')
    p.add_argument('--dev-count', type=int, default=12)
    p.add_argument('--seed', type=int, default=42)
    args = parser.parse_args(argv)
    if args.command == 'propose':
        if args.env_file:
            load_env(args.env_file)
        config = load_config(args.config)
        endpoint(resolve_model(config, 'annotator'))  # fail fast on missing credentials, before any item
        rows = read_json(args.input)
        if args.limit:
            keep = {str(r['question_id']) for r in ku_rows(rows)[:args.limit]}
            rows = [r for r in rows if str(r['question_id']) in keep]
        client = Client(Cache(args.cache), TokenCounter(), config.get('budget'))
        output = Path(args.output)
        log = Path(args.log) if args.log else output.with_suffix('.annotations.jsonl')
        records = propose(rows, config, client, output, log)
        print(json.dumps({'rows': len(records), 'flagged': sum(bool(r['flags']) for r in records),
                          'new_value_in_remaining_session': sum(r['new_value_in_remaining_session'] == 'yes' for r in records),
                          'annotator_attempts': client.attempts, 'cache_hits': client.cache_hits,
                          'physical_usage': client.physical_usage.__dict__, 'csv': str(output)}, indent=2))
    elif args.command == 'ages':
        ages = []
        for row in ku_rows(read_json(args.input)):
            info = structure(row)
            ages.append({'probe_id': info['probe_id'], 'hidden': info['age_hidden_days'], 'still_true': info['age_still_true_days']})
        print(json.dumps(age_report(ages), indent=2))
    else:
        build(args)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, FileNotFoundError, KeyError) as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        sys.exit(2)
