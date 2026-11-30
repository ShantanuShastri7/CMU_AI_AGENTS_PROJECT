"""Where do retention-suite errors come from: extraction, storage, retrieval or the reader?

Reads finished runs (results.jsonl + stores/) and never calls a model. An error is a wrong
during-trip probe or a stale call; a probe that is both counts once. For each error we follow
the memory the reader needed through the pipeline and name the step where it disappears:

    extracted -> stored (not evicted) -> date check (C2) -> top-k ranking -> shown -> reader

If the needed memory was shown and the action is still wrong, the error is the reader's.
Retrieval is rebuilt from the saved facts and must reproduce the saved record ids exactly.

The memory needed at question date t depends on the probe:
    stay     the right action is a city search: that city, with dates that include t
    changed  the user already said the plan changed (cancelled, overlapping): a record saying so
    ended    any other stale call: the searched city, with an end date that has passed
             (for `cancelled` and `overlapping` after the trip, either `changed` or `ended`)

Two readings are reported. `single`, the wording of the brief and the one decisions use, needs
the city and its dates in one record. `combined` also accepts them in separate records that
came from the same message. A record "names" a city if the city appears in a field the reader
sees (entity, attribute, value, scope); quotes are never shown to the reader.

    python3 -m memory_canvas.error_attribution --data DATA --output-dir DIR \\
        --run CONDITION=RUN_DIR [--run CONDITION=RUN_DIR ...]
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re

from .data import load_histories
from .memory import RETENTION_CONDITIONS, FactCanvas, applicable, known_facts, words
from .metrics import latest_results
from .reader import ACTION_METRIC
from .tokens import TokenCounter
from .types import Fact, History, Question, QueryPlan, digest

ISO = re.compile(r'\d{4}-\d{2}-\d{2}')
START = re.compile(r'arriv|check.?in|start|begin', re.I)
END = re.compile(r'depart|check.?out|end|leav|until', re.I)
# Scenarios in which the user says the plan changed, and the words that identify that message.
CHANGE_MESSAGE = {'cancelled': 'cut short', 'overlapping': 'uncertain'}
CHANGED = re.compile(r'cut.?short|ended.?early|undisclosed|not.?disclosed|after.?leaving|departure.?date|'
                     r'end.?date|uncertain|unconfirmed|not.?confirmed|possible|candidate|conditional', re.I)
READINGS = ('single', 'combined')
STEPS = ('extraction', 'evicted', 'date_check', 'ranking', 'packing', 'reader')
# The three causes asked for in the brief. Eviction is a storage-policy loss, kept apart.
CAUSE = {'extraction': 'extraction', 'evicted': 'storage', 'date_check': 'retrieval',
         'ranking': 'retrieval', 'packing': 'retrieval', 'reader': 'reader'}
FIELDS = ['condition', 'question_id', 'scenario', 'phase', 'asked', 'gold', 'predicted', 'wrong_during',
          'stale_call', 'needed', 'cause', 'step', 'cause_combined', 'step_combined', 'city_shown',
          'old_city_end_date', 'old_city_records_shown', 'stored_keys', 'question_matches_a_memory',
          'user_said', 'trip_records_extracted', 'needed_records', 'trip_records_shown']


def plain(text: str | None) -> str:
    return ' ' + ' '.join(re.findall(r'[a-z0-9]+', (text or '').casefold())) + ' '


def visible(fact: Fact) -> str:
    return ' | '.join((fact.entity, fact.attribute, fact.value, fact.scope))


def names(fact: Fact, city: str) -> bool:
    return any(plain(city) in plain(part) for part in (fact.entity, fact.attribute, fact.value, fact.scope))


def span(fact: Fact) -> tuple[str | None, str | None]:
    """Start and end day stated by one record, in its date fields or as a date in its value."""
    start = fact.valid_from[:10] if fact.valid_from else None
    end = fact.valid_to[:10] if fact.valid_to else None
    dates = ISO.findall(fact.value)
    if len(dates) == 2:
        start, end = start or dates[0], end or dates[1]
    elif len(dates) == 1:
        if START.search(fact.attribute):
            start = dates[0]
        elif END.search(fact.attribute):
            end = end or dates[0]
    return start, end


def has_memory(facts: list[Fact], needed: str, city: str | None, day: str, reading: str,
               change_source: str | None) -> bool:
    """Do these records hold the needed memory? Retractions are never shown, so they never count."""
    facts = [f for f in facts if f.operation != 'retract']
    if needed == 'changed':
        return any(f.source_id == change_source and CHANGED.search(visible(f)) for f in facts)
    if needed == 'changed_or_ended':
        return (has_memory(facts, 'changed', city, day, reading, change_source)
                or has_memory(facts, 'ended', city, day, reading, change_source))
    for fact in facts:
        if not names(fact, city):
            continue
        group = [fact] if reading == 'single' else [f for f in facts if f.source_id == fact.source_id]
        starts = {s for s, _ in map(span, group) if s}
        ends = {e for _, e in map(span, group) if e}
        if needed == 'ended' and any(e <= day for e in ends):
            return True
        if needed == 'stay' and any(s <= day < e for s in starts for e in ends):
            return True
    return False


def stages(canvas: FactCanvas, question: Question, condition: str, saved_ids: list[str]) -> dict[str, list[Fact]]:
    """Records surviving each step. Stops if retrieval cannot be reproduced from the saved facts."""
    view = canvas.retrieve(question.text, QueryPlan('current', None, question.text), condition, question.date)
    if view.retained_ids != saved_ids:
        raise ValueError(f'{question.id}: rebuilt retrieval differs from the saved run')
    extracted = known_facts(list(canvas.facts), question.date)
    stored = canvas.replay.at(question.date, condition)[0] if condition in RETENTION_CONDITIONS else extracted
    groups = defaultdict(list)
    for fact in stored:
        groups[fact.key].append(fact)
    dated = [f for chain in groups.values() for f in applicable(chain, question.date)]
    candidates = {tuple(key) for key in view.candidate_keys}
    shown = set(view.retained_ids)
    return {'extraction': extracted, 'evicted': stored, 'date_check': dated,
            'ranking': [f for f in dated if f.key in candidates], 'packing': [f for f in dated if f.id in shown]}


def lost_at(survivors: dict[str, list[Fact]], *need) -> str:
    """First step after which the needed memory is missing; 'reader' if it was shown."""
    return next((step for step, facts in survivors.items() if not has_memory(facts, *need)), 'reader')


def describe(fact: Fact) -> str:
    prefix = 'RETRACT ' if fact.operation == 'retract' else ''
    dates = ''.join(f', {label} {value[:10]}' for label, value in
                    (('from', fact.valid_from), ('to', fact.valid_to)) if value)
    return f'{prefix}{visible(fact)} (said {(fact.observed_at or "?")[:10]}{dates})'


def attribute(history: History, question: Question, row: dict, canvas: FactCanvas) -> dict:
    day = question.date[:10]
    survivors = stages(canvas, question, row['condition'], row['memory'][0]['retained_ids'])
    gold = question.answers[0].partition(': ')[2]
    predicted = row['prediction'].partition(': ')[2]
    stale = bool(row.get('stale_action'))
    marker = CHANGE_MESSAGE.get(history.source)
    change = next((s.id for s in history.sessions if marker and marker in s.text
                   and s.observed_at <= question.date), None)
    if gold and question.category == 'during':
        needed, city = 'stay', gold
    elif change:
        needed, city = ('changed_or_ended' if question.category == 'after' else 'changed'), predicted
    else:
        needed, city = 'ended', predicted
    steps = {reading: lost_at(survivors, needed, city, day, reading, change) for reading in READINGS}
    shown = survivors['packing']
    old = [f for f in shown if stale and names(f, predicted)]
    stored_docs = [set(words(f'{f.entity} {f.attribute} {f.scope} {f.value}')) for f in survivors['evicted']]
    trip_sources = {s.id for s in history.sessions if s.id.endswith('-s0') or s.id == change
                    or any(plain(c) in plain(s.text) for c in (gold, predicted) if c)}
    stated = [f for f in survivors['extraction']
              if has_memory([f], needed, city, day, 'single', change)]
    return {
        'condition': row['condition'], 'question_id': question.id, 'scenario': history.source,
        'phase': question.category, 'asked': day, 'gold': question.answers[0],
        'predicted': row['prediction'], 'wrong_during': question.category == 'during' and row['score'] != 1,
        'stale_call': stale, 'needed': needed,
        'cause': CAUSE[steps['single']], 'step': steps['single'],
        'cause_combined': CAUSE[steps['combined']], 'step_combined': steps['combined'],
        'city_shown': any(names(f, city) for f in shown) if city else '',
        'old_city_end_date': '' if not stale else
            'date field' if any(f.valid_to for f in old) else
            'in the text only' if any(span(f)[1] for f in old) else 'none',
        'old_city_records_shown': ' || '.join(map(describe, old)),
        'stored_keys': len({f.key for f in survivors['evicted']}),
        'question_matches_a_memory': any(set(words(question.text)) & doc for doc in stored_docs),
        'user_said': ' || '.join(f'{s.observed_at[:10]} {s.text}' for s in history.sessions
                                 if s.id in trip_sources and s.observed_at <= question.date),
        'trip_records_extracted': ' || '.join(describe(f) for f in survivors['extraction']
                                              if f.source_id in trip_sources),
        'needed_records': ' || '.join(map(describe, stated)),
        'trip_records_shown': ' || '.join(describe(f) for f in shown if f.source_id in trip_sources),
    }


def run_rows(histories: list[History], condition: str, run_dir: Path,
             exclude: frozenset[str] = frozenset()) -> tuple[list[dict], dict]:
    """Errors and counts for one run, without the timelines in `exclude`."""
    manifest = json.loads((run_dir / 'manifest.json').read_text())
    if manifest['dataset_sha256'] != digest([h.to_dict() for h in histories]):
        raise ValueError(f'{run_dir} was run on a different dataset')
    exp = manifest['config']['experiment']
    results = {r['question_id']: r for r in latest_results(run_dir / 'results.jsonl')
               if r['condition'] == condition and r.get('replicate', 0) == 0}
    errors, visibility, matched, crowded, actions = [], Counter(), 0, 0, 0
    for history in histories:
        if history.id in exclude:
            continue
        saved = json.loads((run_dir / 'stores' / f'{digest(history.id)[:24]}.json').read_text())
        canvas = FactCanvas(history, [Fact(**f) for f in saved['facts']], TokenCounter(),
                            int(exp['memory_tokens']), int(exp['top_k']), int(exp['raw_chunk_chars']),
                            storage_bytes=exp.get('storage_bytes') if condition in RETENTION_CONDITIONS else None,
                            retrieval=exp.get('retrieval', 'standard'))
        for question in history.questions:
            if question.metric != ACTION_METRIC:
                continue
            row = results[question.id]
            if row['status'] != 'ok':
                raise ValueError(f'{question.id} did not finish in {run_dir}')
            item = attribute(history, question, row, canvas)
            actions += 1
            matched += item['question_matches_a_memory']
            crowded += item['stored_keys'] > int(exp['top_k'])
            if item['needed'] == 'stay':
                visibility['shown' if item['city_shown'] else 'not shown',
                           'right' if row['score'] == 1 else 'wrong'] += 1
            if item['wrong_during'] or item['stale_call']:
                errors.append(item)
    context = {
        'action_probes': actions,
        'probes_whose_question_matches_no_stored_memory': actions - matched,
        'probes_with_more_keys_than_top_k': crowded,
        'during_probes_with_a_city_answer': {
            f'city {shown}': {'right': visibility[shown, 'right'],
                              'probes': visibility[shown, 'right'] + visibility[shown, 'wrong']}
            for shown in ('shown', 'not shown')},
    }
    return errors, context


def summarize_errors(errors: list[dict]) -> dict:
    def counts(column: str, rows: list[dict], order) -> dict:
        found = Counter(r[column] for r in rows)
        return {name: found[name] for name in order if found[name]}

    stale = [r for r in errors if r['stale_call']]
    out = {'errors': len(errors), 'wrong_during': sum(r['wrong_during'] for r in errors),
           'stale_calls': len(stale), 'both': sum(r['wrong_during'] and r['stale_call'] for r in errors)}
    for reading, suffix in (('single', ''), ('combined', '_combined')):
        reader = sum(r['cause' + suffix] == 'reader' for r in errors)
        out[reading] = {'by_step': counts('step' + suffix, errors, STEPS),
                        'wrong_during_by_step': counts('step' + suffix, [r for r in errors if r['wrong_during']], STEPS),
                        'stale_calls_by_step': counts('step' + suffix, stale, STEPS),
                        'by_cause': counts('cause' + suffix, errors, ('extraction', 'storage', 'retrieval', 'reader')),
                        'reader_errors': reader, 'reader_share': reader / len(errors) if errors else None}
    # Not a "right memory shown" count: an upper bound that also includes undated or partial records.
    out['city_named_in_anything_shown'] = sum(bool(r['city_shown']) for r in errors)
    out['stale_calls_by_old_city_end_date'] = counts('old_city_end_date', stale,
                                                     ('none', 'in the text only', 'date field'))
    return out


def examples(errors: list[dict], per_step: int = 3) -> list[dict]:
    """Up to `per_step` errors of each step, in id order, preferring scenarios not used yet."""
    out = []
    for step in STEPS:
        rows = sorted((r for r in errors if r['step'] == step), key=lambda r: (r['question_id'], r['condition']))
        first = {r['scenario']: r for r in reversed(rows)}
        varied = [r for r in rows if first[r['scenario']] is r]
        out += (varied + [r for r in rows if r not in varied])[:per_step]
    return out


def examples_markdown(errors: list[dict]) -> str:
    labels = {
        'extraction': 'Extraction: no single record with the right city and dates',
        'evicted': 'Storage: the record was evicted from the bounded store before the question',
        'date_check': 'Retrieval: C2 hid the dated record as expired, and an undated one was shown',
        'ranking': 'Retrieval: the record was stored but did not make the top 8',
        'packing': 'Retrieval: the record did not fit the prompt budget',
        'reader': 'Reader: the needed memory was shown and the action was still wrong'}
    lines = ['# Error examples', '',
             'Written by `memory_canvas.error_attribution` from the saved runs, not by hand. Up to three per',
             'step, in question-id order, one per scenario first. Each record reads `entity | attribute |',
             'value | scope`, then when it was said and any dates it carries. `RETRACT` records are stored',
             'but never shown.', '']
    previous = None
    for r in examples(errors):
        if r['step'] != previous:
            lines += [f"## {labels[r['step']]}", '']
            previous = r['step']
        kinds = ' and '.join(name for name, flag in (('wrong during-trip probe', r['wrong_during']),
                                                     ('stale call', r['stale_call'])) if flag)
        lines += [f"**{r['question_id']}** ({r['condition']}, {kinds}). Asked {r['asked']}. "
                  f"Right action: `{r['gold']}`. Chosen: `{r['predicted']}`.", '']
        for title, column in (('The user said', 'user_said'), ('Extracted from those messages', 'trip_records_extracted'),
                              ('Records that held the needed memory', 'needed_records'),
                              ('Shown to the reader from those messages', 'trip_records_shown')):
            items = r[column].split(' || ') if r[column] else ['(none)']
            lines += [f'- {title}:', *(f'  - {item}' for item in items)]
        lines.append('')
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--data', required=True)
    parser.add_argument('--run', action='append', required=True, metavar='CONDITION=RUN_DIR')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    histories = load_histories(args.data)
    everything, result = [], {'definitions': __doc__.strip().split('\n\n    python3')[0], 'runs': {}}
    for item in args.run:
        condition, _, run_dir = item.partition('=')
        if not run_dir:
            raise SystemExit(f'Expected CONDITION=RUN_DIR, got {item}')
        errors, context = run_rows(histories, condition, Path(run_dir))
        everything += errors
        result['runs'][condition] = {**summarize_errors(errors), 'context': context}
    result['pooled'] = {**summarize_errors(everything),
                        'examples': [[r['condition'], r['question_id']] for r in examples(everything)]}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / 'error_attribution.json').write_text(json.dumps(result, indent=2) + '\n')
    (args.output_dir / 'error_examples.md').write_text(examples_markdown(everything))
    with (args.output_dir / 'error_attribution.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator='\n')
        writer.writeheader()
        writer.writerows(everything)
    print(json.dumps({name: {k: v for k, v in run.items() if k != 'examples'}
                      for name, run in [*result['runs'].items(), ('pooled', result['pooled'])]}, indent=2))


if __name__ == '__main__':
    main()
