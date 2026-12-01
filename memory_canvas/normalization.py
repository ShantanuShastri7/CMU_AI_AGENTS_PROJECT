"""Conservative, query-independent normalization of fact keys.

No answer labels, entity-specific rules, fuzzy matching, or model calls. Raw
fact fields, IDs, source quotes and extraction cache entries remain unchanged.
Unknown relations/scopes are retained rather than guessed to be synonyms.
"""
from __future__ import annotations

import re
import unicodedata

NORMALIZATION_VERSION = 'conservative-key-v1'


def relation_surface(value: str) -> str:
    value = unicodedata.normalize('NFKC', value).casefold().strip()
    return re.sub(r'\s+', ' ', re.sub(r'[_-]+', ' ', value))


# Only equivalent predicate directions are merged. For example "director of"
# is deliberately not treated as "director", nor "nationality" as "citizenship".
_ALIASES = {
    'citizen of': 'citizenship', 'country of citizenship': 'citizenship',
    'associated sport': 'sport', 'associated with sport': 'sport',
    'famous for': 'known for',
    'employed by': 'employer', 'works for': 'employer',
    'married to': 'spouse',
    'plays position': 'position', 'playing position': 'position',
    'performed by': 'performer',
    'founded by': 'founder', 'produced by': 'producer', 'developed by': 'developer',
    'type of music': 'music genre', 'music type': 'music genre',
}

# Exact generic labels emitted as type/domain tags, not named contexts.
# Home/work, personal/business, countries, dates and other unknown scopes stay.
_UNSCOPED = {'', 'general', 'current'}
_TYPE_SCOPES = {
    'citizenship': {'country'},
    'sport': {'sports', 'sports history'},
    'head of state': {'country', 'politics', 'government'},
    'head of government': {'country', 'politics', 'government'},
}


def normalize_attribute(value: str) -> str:
    value = relation_surface(value)
    return _ALIASES.get(value, value)


def normalize_scope(value: str, attribute: str) -> str:
    value = relation_surface(value)
    if value in _UNSCOPED or normalize_attribute(value) == attribute:
        return ''
    if value in _TYPE_SCOPES.get(attribute, set()):
        return ''
    return value


def normalization_audit(facts) -> dict:
    def old_key(fact):
        return tuple(re.sub(r'\s+', ' ', value.casefold().strip())
                     for value in (fact.entity, fact.attribute, fact.scope))
    changes = [{'fact_id': f.id, 'raw_key': list(old_key(f)), 'canonical_key': list(f.key)}
               for f in facts if old_key(f) != f.key]
    return {'version': NORMALIZATION_VERSION, 'changed_records': len(changes),
            'raw_keys': len({old_key(f) for f in facts}),
            'canonical_keys': len({f.key for f in facts}), 'changes': changes}
