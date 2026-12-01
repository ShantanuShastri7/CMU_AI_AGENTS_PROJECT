from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode()).hexdigest()


def timestamp(value: str | None) -> str | None:
    """Canonical UTC dates; reject ambiguous free-text dates instead of guessing."""
    if value is None or value == "":
        return None
    value = str(value).strip()
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        # Native LongMemEval timestamps; no fuzzy/free-text parsing.
        match = re.fullmatch(r'(\d{4}/\d{2}/\d{2})(?: \([A-Za-z]{3}\))?(?: (\d{2}:\d{2}(?::\d{2})?))?', value)
        if not match:
            raise ValueError('Unsupported date format; use ISO or native LongMemEval timestamps') from None
        date, clock = match.groups()
        dt = datetime.fromisoformat(date.replace('/', '-') + 'T' + (clock or '00:00'))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def canonical(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold().strip())


@dataclass
class Session:
    id: str
    text: str
    observed_at: str | None = None


@dataclass
class Question:
    id: str
    text: str
    answers: list[str]
    category: str = "qa"
    date: str | None = None
    metric: str = "substring_exact_match"
    # Scoring-only annotations: never supplied to memory/extractor/planner/reader.
    evidence_ids: list[str] = field(default_factory=list)
    stale_answers: list[str] = field(default_factory=list)
    abstention: bool = False


@dataclass
class History:
    id: str
    benchmark: str
    sessions: list[Session]
    questions: list[Question]
    source: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, item: dict) -> History:
        return cls(id=str(item["id"]), benchmark=item["benchmark"],
                   sessions=[Session(**s) for s in item["sessions"]],
                   questions=[Question(**q) for q in item["questions"]],
                   source=item.get("source", ""))


@dataclass
class Fact:
    id: str
    entity: str
    attribute: str
    value: str
    source_id: str
    quote: str
    ordinal: int
    scope: str = ""
    operation: str = "set"  # set: exclusive state; add: event/multi-value; retract: value
    observed_at: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    record_type: str = 'fact'  # source_excerpt: unresolved verbatim ingestion fallback

    @property
    def key(self) -> tuple[str, str, str]:
        from .normalization import normalize_attribute, normalize_scope
        attribute = normalize_attribute(self.attribute)
        return canonical(self.entity), attribute, normalize_scope(self.scope, attribute)

    @property
    def effective(self) -> str | None:
        return self.valid_from or self.observed_at


@dataclass(frozen=True)
class QueryPlan:
    mode: str = "current"  # current / as_of / history
    as_of: str | None = None
    terms: str = ""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    missing_usage_calls: int = 0
    estimated_calls: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(**{k: getattr(self, k) + getattr(other, k) for k in asdict(self)})

    def scaled(self, factor: float) -> dict:
        return {k: v * factor for k, v in asdict(self).items()}


@dataclass
class Completion:
    message: dict
    usage: Usage
    finish_reason: str
    cache_hit: bool = False
    cache_key: str | None = None


class BudgetExceeded(RuntimeError):
    pass


class ContextTooLong(RuntimeError):
    pass
