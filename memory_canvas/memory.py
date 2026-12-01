from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import json
import math
import re
from typing import Protocol

from .tokens import TokenCounter, pack_blocks
from .types import Fact, History, QueryPlan, canonical, digest, timestamp

CONDITIONS = {'C0', 'C1', 'C2', 'C3', 'raw_rag', 'recent', 'full_history', 'no_memory'}


def words(text: str) -> list[str]:
    # Model-generated attributes often use snake_case and compact model names.
    # Use the same decomposition for queries and documents, without consulting
    # answers or adding entity-specific aliases.
    text = re.sub(r'(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])', ' ', text.casefold())
    return re.findall(r'[^\W_]+', text)


def rank(query: str, documents: list[str]) -> list[int]:
    """Small dependency-free BM25 index, rebuilt over eligible (non-future) records."""
    if not documents:
        return []
    counts = [Counter(words(d)) for d in documents]
    lengths = [sum(x.values()) for x in counts]
    average = max(1, sum(lengths) / len(lengths))
    dfs = Counter(term for doc in counts for term in doc)
    scores = []
    for i, doc in enumerate(counts):
        score = 0.0
        for term in set(words(query)):
            tf = doc[term]
            if tf:
                idf = math.log(1 + (len(documents) - dfs[term] + .5) / (dfs[term] + .5))
                score += idf * tf * 2.2 / (tf + 1.2 * (.25 + .75 * lengths[i] / average))
        scores.append(score)
    return sorted(range(len(documents)), key=lambda i: (-scores[i], i))


def known_facts(facts: list[Fact], cutoff: str | None) -> list[Fact]:
    return [f for f in facts if not cutoff or not f.observed_at or f.observed_at <= cutoff]


def order(fact: Fact):
    # Sequence is the clock for undated MAB contexts. Never invent wall-clock dates.
    return (fact.effective or '', fact.ordinal)


def applicable(chain: list[Fact], target: str | None) -> list[Fact]:
    """Exclusive state + persistent events + explicit tombstones; no age-based expiry.

    Latest set/retract is chosen BEFORE checking validity end, preventing old values
    from reviving after a newer state expires. Unknown dates stay eligible/uncertain.
    """
    eligible = [f for f in chain if not target or not f.effective or f.effective <= target]
    eligible.sort(key=order)
    state = None
    events: dict[str, Fact] = {}
    for f in eligible:
        value = canonical(f.value)
        if f.operation == 'set':
            state = f
        elif f.operation == 'add':
            events[value] = f
        else:
            events.pop(value, None)
            if state and canonical(state.value) == value:
                state = None
    values = ([state] if state else []) + list(events.values())
    return [f for f in values if not target or not f.valid_to or target < f.valid_to]


@dataclass
class MemoryView:
    text: str
    retained_ids: list[str]
    dropped_records: int
    candidate_keys: list[list[str]]
    memory_tokens: int
    stored_records: int
    stored_bytes: int
    budgeted: bool = True
    stored_source_excerpt_records: int = 0
    retained_source_excerpt_records: int = 0

    def audit(self):
        data = asdict(self)
        data.pop('text')
        return data


class MemoryBackend(Protocol):
    """A backend never receives gold answers, evidence labels, or mutable QA output."""
    def retrieve(self, query: str, plan: QueryPlan, condition: str, cutoff: str | None) -> MemoryView: ...


class FactCanvas:
    def __init__(self, history: History, facts: list[Fact], counter: TokenCounter,
                 memory_tokens=2048, top_k=8, raw_chunk_chars=4000):
        self.history, self.facts, self.counter = history, tuple(facts), counter
        self.budget, self.top_k, self.raw_chunk_chars = memory_tokens, top_k, raw_chunk_chars
        if top_k < 1:
            raise ValueError('top_k must be positive')

    def retrieve(self, query: str, plan: QueryPlan, condition: str, cutoff: str | None) -> MemoryView:
        if condition not in CONDITIONS:
            raise ValueError(f'Unknown memory condition: {condition}')
        cutoff = timestamp(cutoff)
        facts = known_facts(list(self.facts), cutoff)
        groups = defaultdict(list)
        for fact in facts:
            groups[fact.key].append(fact)
        if condition == 'C1':
            # Logical overwrite snapshot at observation cutoff. No discarded history is
            # used for ranking or answering, and current-state semantics match C2.
            facts = [f for chain in groups.values() for f in applicable(chain, cutoff)]
            groups = defaultdict(list)
            for fact in facts:
                groups[fact.key].append(fact)
        target = plan.as_of if plan.mode == 'as_of' else cutoff
        blocks, candidate_keys = [], []
        stored = facts
        if condition in {'C0', 'C1', 'C2', 'C3'}:
            keys = sorted(groups)
            docs = [' '.join(f'{f.entity} {f.attribute} {f.scope} {f.value}' for f in groups[k]) for k in keys]
            candidate_keys = [keys[i] for i in rank(query, docs)[:self.top_k]]
            if condition == 'C0':
                # Same key candidates, relevance-only ranking within candidate facts.
                candidate = [f for key in candidate_keys for f in groups[key]]
                indices = rank(query, [f'{f.entity} {f.attribute} {f.scope} {f.value}' for f in candidate])
                chosen = [(candidate[i], None) for i in indices]
            else:
                chosen = []
                for key in candidate_keys:
                    chain = sorted(groups[key], key=order, reverse=True)
                    active = {f.id for f in applicable(chain, target)}
                    for f in chain:
                        if condition == 'C1' or (condition == 'C2' and (plan.mode == 'history' or f.id in active)):
                            chosen.append((f, 'latest_snapshot' if condition == 'C1' else
                                           'historical_record' if plan.mode == 'history' else 'applicable'))
                        elif condition == 'C3':
                            status = ('applicable' if f.id in active else
                                      'future_effective' if target and f.effective and f.effective > target else
                                      'retraction' if f.operation == 'retract' else 'inactive_or_superseded')
                            chosen.append((f, status))
            for fact, status in chosen:
                row = asdict(fact)
                row.pop('quote')  # Source provenance is retained in the store, not repeated in reader context.
                if fact.record_type == 'fact':
                    row.pop('record_type')  # Preserve the established reader format for extracted facts.
                else:
                    status = 'unresolved_source'
                if status:
                    row['status'] = status
                blocks.append((fact.id, json.dumps(row, ensure_ascii=False)))
        elif condition in {'raw_rag', 'recent', 'full_history'}:
            from .data import chunks
            sessions = [s for s in self.history.sessions if not cutoff or not s.observed_at or s.observed_at <= cutoff]
            raw = [(f'source-{digest([s.id, s.observed_at])[:16]}:{i}', json.dumps({'source_id': s.id, 'observed_at': s.observed_at, 'text': part}, ensure_ascii=False))
                   for s in sessions for i, part in enumerate(chunks(s.text, self.raw_chunk_chars))]
            stored = [asdict(s) for s in sessions]
            if condition == 'raw_rag':
                blocks = [raw[i] for i in rank(query, [x[1] for x in raw])[:self.top_k]]
            elif condition == 'recent':
                blocks = list(reversed(raw))
            else:
                blocks = raw
        else:
            stored = []
        serial = json.dumps([asdict(f) if isinstance(f, Fact) else f for f in stored], ensure_ascii=False)
        if condition == 'full_history':
            text, ids, dropped = '\n\n'.join(v for _, v in blocks), [k for k, _ in blocks], 0
        else:
            text, ids, dropped = pack_blocks(blocks, self.budget, self.counter)
        excerpts = {f.id for f in stored if isinstance(f, Fact) and f.record_type == 'source_excerpt'}
        return MemoryView(text, ids, dropped, [list(k) for k in candidate_keys], self.counter.count(text),
                          len(stored), len(serial.encode()), condition != 'full_history',
                          len(excerpts), len(excerpts.intersection(ids)))
