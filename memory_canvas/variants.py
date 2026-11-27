"""Reader variants for the confirm-before-trust ablation.

Only what the reader sees and may reply changes. Retrieval, packing and the retained
record ids are identical across variants: age fields are added to records that the
memory backend already selected and packed, never before.

    baseline  READER_PROMPT, byte for byte
    neutral   baseline minus the "do not infer expiry" sentence
    age       neutral + record ages + one sentence allowing age to be used
    doubt     age + one sentence on typical persistence + ANSWER/UNSURE reply tags
    confirm   doubt, with a CONFIRM tag for asking the user to confirm
"""
from __future__ import annotations

from datetime import datetime
import json
import re

VARIANTS = ('baseline', 'neutral', 'age', 'doubt', 'confirm')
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


def system_prompt(base: str, variant: str) -> str:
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
    out, placed = {}, False
    for key, value in record.items():
        out[key] = value
        if key == 'observed_at':
            out.update(extra)
            placed = True
    if not placed:
        out.update(extra)
    return out


def annotate_memory(text: str, question_date: str | None, retained_ids: list[str] | None = None) -> str:
    """Add ages to already-packed records. Order and membership are unchanged."""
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
        records.append(json.dumps(with_age(record, question_date), ensure_ascii=False))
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
