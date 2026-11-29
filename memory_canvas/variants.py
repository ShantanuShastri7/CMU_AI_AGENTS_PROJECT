"""Reader variants for the confirm-before-trust (text) and freshness (tool-choice) ablations.

Only what the reader sees and may reply changes. Retrieval, packing and the retained
record ids are identical across variants: age and status fields are added to records
that the memory backend already selected and packed, never before.

Text probes (phase 1). The status variants leave text probes exactly as in baseline.
    baseline  READER_PROMPT, byte for byte
    neutral   baseline minus the "do not infer expiry" sentence
    age       neutral + record ages + one sentence allowing age to be used
    doubt     age + one sentence on typical persistence + ANSWER/UNSURE reply tags
    confirm   doubt, with a CONFIRM tag for asking the user to confirm

Action probes (phase 2). The reply is a tool call in every variant, so the format never changes.
    baseline     ACTION_PROMPT and memory, byte for byte
    status       each record gets a computed time_status + one sentence saying it is reliable
    status_hint  status + one sentence on records with no stated end date
"""
from __future__ import annotations

from datetime import datetime
import json
import math
import re
from typing import Callable

VARIANTS = ('baseline', 'neutral', 'age', 'doubt', 'confirm')
ACTION_VARIANTS = ('baseline', 'status', 'status_hint')
STATUS_VARIANTS = {'status', 'status_hint'}
AGE_VARIANTS = {'age', 'doubt', 'confirm'}
TAGS = {'doubt': ('ANSWER', 'UNSURE'), 'confirm': ('ANSWER', 'UNSURE', 'CONFIRM')}

# Frozen wording. Change only on the development split, and before any test run.
EXPIRY_SENTENCE = ' Do not infer that an old fact expired.'
AGE_SENTENCE = (' Each memory record states how long before the question it was recorded; '
                'you may take that age into account.')
DOUBT_SENTENCE = (' For an old memory, consider whether that kind of fact usually still holds '
                  'after that much time.')
FORMAT = {
    'doubt': ('\nStart your reply with "ANSWER:" and the answer, or with "UNSURE:" and the last '
              'known value if you are not sure it is still true.'),
    'confirm': ('\nStart your reply with "ANSWER:" and the answer, with "UNSURE:" and the last '
                'known value if you are not sure it is still true, or with "CONFIRM:" and a short '
                'question asking the user to confirm the last known value.'),
}


# Phase 2 wording. Revised on the development sets only (results/freshness/wording_log.md),
# then frozen before any test run.
STATUS_SENTENCE = ('\nEach memory record has a time_status that is computed from its dates and the question '
                   'date and is reliable.')
HINT_SENTENCE = (' If a record has no stated end date, consider whether that kind of situation usually '
                 'still holds after that long, and use clarify_location if it likely does not.')


def action_prompt(base: str, variant: str) -> str:
    if variant not in ACTION_VARIANTS:
        raise ValueError(f'reader_variant {variant} is defined for text probes only')
    if variant == 'baseline':
        return base
    return base + STATUS_SENTENCE + (HINT_SENTENCE if variant == 'status_hint' else '')


def system_prompt(base: str, variant: str) -> str:
    if variant in STATUS_VARIANTS:
        variant = 'baseline'  # These variants change action probes only.
    if variant not in VARIANTS:
        raise ValueError(f'Unknown reader_variant: {variant}')
    if variant == 'baseline':
        return base
    if base.count(EXPIRY_SENTENCE) != 1:
        raise ValueError('Reader prompt no longer contains the expiry sentence exactly once')
    if variant == 'neutral':
        return base.replace(EXPIRY_SENTENCE, '')
    added = AGE_SENTENCE + (DOUBT_SENTENCE if variant in TAGS else '')
    return base.replace(EXPIRY_SENTENCE, added) + FORMAT.get(variant, '')


def _days(record_date: str, question_date: str) -> int:
    seconds = (datetime.fromisoformat(question_date) - datetime.fromisoformat(record_date)).total_seconds()
    return int(seconds // 86400)


def age_text(days: int) -> str:
    if days < 0:
        return 'recorded after the question date'
    if days == 0:
        return 'less than 1 day before this question'
    return f'{days} day{"s" if days != 1 else ""} before this question'


def with_age(record: dict, question_date: str | None) -> dict:
    """Insert age fields right after observed_at. Undated records say so; nothing is guessed."""
    observed = record.get('observed_at')
    if observed and question_date:
        days = _days(observed, question_date)
        extra = {'age_days': days, 'age': age_text(days)}
    elif not observed:
        extra = {'age': 'unknown: this record has no date'}
    else:
        extra = {'age': 'unknown: the question has no date'}
    return insert_after(record, 'observed_at', extra)


def insert_after(record: dict, after: str, extra: dict) -> dict:
    out, placed = {}, False
    for key, value in record.items():
        out[key] = value
        if key == after:
            out.update(extra)
            placed = True
    if not placed:
        out.update(extra)
    return out


def _count(days: int) -> str:
    return f'{days} day{"s" if days != 1 else ""}'


def time_status(record: dict, question_date: str | None) -> str:
    """Where a record stands at the question date, from its own date fields only.

    The end date is exclusive, as in memory.applicable: on that date the record has ended.
    Any valid_to counts the same way, whether the user stated it or a model predicted it.
    """
    start, end, recorded = (datetime.fromisoformat(record[key]) if record.get(key) else None
                            for key in ('valid_from', 'valid_to', 'observed_at'))
    if not question_date or not (start or end or recorded):
        return 'unknown'
    now = datetime.fromisoformat(question_date)

    def since(then: datetime) -> int:
        return math.floor((now - then).total_seconds() / 86400)

    def until(then: datetime) -> int:
        return math.ceil((then - now).total_seconds() / 86400)

    def ago(then: datetime) -> str:
        return f'{_count(since(then))} ago' if since(then) > 0 else 'today'

    if end:
        if now >= end:
            return f'ended {ago(end)}'
        if start is None:
            return f'active now, ends in {_count(until(end))}'
        if now < start:
            return f'upcoming, starts in {_count(until(start))}'
        length = math.ceil((end - start).total_seconds() / 86400)
        return f'active now, day {since(start) + 1} of {length}'
    status = 'no end date stated, ' + (
        'recording date unknown' if recorded is None else
        'recorded after the question date' if recorded > now else f'recorded {ago(recorded)}')
    return status + (f', starts in {_count(until(start))}' if start and start > now else '')


def with_status(record: dict, question_date: str | None) -> dict:
    """Insert time_status right after the date fields."""
    return insert_after(record, 'valid_to', {'time_status': time_status(record, question_date)})


def annotate_memory(text: str, question_date: str | None, retained_ids: list[str] | None = None,
                    annotate: Callable[[dict, str | None], dict] = with_age) -> str:
    """Add ages (or another per-record field) to already-packed records. Order and membership are unchanged."""
    if not text:
        return text
    blocks = text.split('\n\n')
    if retained_ids is not None and len(blocks) != len(retained_ids):
        raise ValueError('Packed memory blocks do not align with retained record ids')
    records = []
    for block in blocks:
        record = json.loads(block)
        if not isinstance(record, dict):
            raise ValueError('Memory record must be a JSON object')
        records.append(json.dumps(annotate(record, question_date), ensure_ascii=False))
    return '\n\n'.join(records)


_TAG = re.compile(r'^\s*[*_`#>\s]*(ANSWER|UNSURE|CONFIRM)[*_`\s]*:[*_`\s]*', re.IGNORECASE)


def parse_reply(text: str, variant: str) -> tuple[str, str, bool | None]:
    """Return (action, scored text, format_miss).

    Non-tag variants are always ANSWER with format_miss None. In doubt/confirm an
    untagged reply, or a tag the variant does not allow, counts as ANSWER over the
    whole reply and is logged as a format miss.
    """
    if variant not in TAGS:
        return 'ANSWER', text, None
    match = _TAG.match(text)
    if not match or match.group(1).upper() not in TAGS[variant]:
        return 'ANSWER', text, True
    return match.group(1).upper(), text[match.end():].strip(), False
