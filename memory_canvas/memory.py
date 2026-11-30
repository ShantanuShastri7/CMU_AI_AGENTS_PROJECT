from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import json
import math
import re
from typing import Protocol

from .tokens import TokenCounter, pack_blocks
from .types import Fact, History, QueryPlan, canonical, timestamp

RETENTION_CONDITIONS = {'C2_recency', 'C2_active', 'C2_pending_active'}
CONDITIONS = {'C0', 'C1', 'C2', 'C3', 'raw_rag', 'recent', 'full_history', 'no_memory'} | RETENTION_CONDITIONS
# standard: BM25 over fact keys, with ties in alphabetical key order.
# pinned (C2 only): keys of records in force on the question date come first, and ties go newest first.
RETRIEVAL_MODES = ('standard', 'pinned')
MAX_PINNED_RECORDS = 4


def words(text: str) -> list[str]:
    return re.findall(r'\w+', text.casefold())


def rank(query: str, documents: list[str], recency: list | None = None) -> list[int]:
    """Small dependency-free BM25 index, rebuilt over eligible (non-future) records.

    Equal scores keep the given order. With `recency`, they go by its values instead, highest first.
    """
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
    if recency is None:
        return sorted(range(len(documents)), key=lambda i: (-scores[i], i))
    # Both sorts are stable, so documents with equal scores and recency also keep the given order.
    newest_first = sorted(range(len(documents)), key=lambda i: recency[i], reverse=True)
    return sorted(newest_first, key=lambda i: -scores[i])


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


def recency(fact: Fact) -> tuple[str, int]:
    """When a record was observed, then its place in the stream. Records with no date count as oldest."""
    return fact.observed_at or '', fact.ordinal


def in_force(fact: Fact, date: str | None) -> bool:
    """Both dates are known and valid_from <= date < valid_to."""
    return bool(date and fact.valid_from and fact.valid_to and fact.valid_from <= date < fact.valid_to)


def validate_store_budget(value: int | None) -> None:
    if value is not None and (type(value) is not int or value < 2):
        raise ValueError('storage_bytes must be an integer >= 2')


def _retention_priority(chain: list[Fact], clock: str | None, policy: str) -> int:
    if clock is None or policy == 'C2_recency':
        return 0
    dated = [f for f in chain if f.operation != 'retract' and f.valid_from and f.valid_to]
    if not dated:
        return 0
    if any(f.valid_from and f.valid_to for f in applicable(chain, clock)):
        return 2
    if policy == 'C2_active':
        return 0
    # Resolve known revisions at both the write clock and any future start dates.
    future_starts = {f.valid_from for f in dated if f.valid_from > clock}
    return int(any(f.valid_from and f.valid_to for target in future_starts for f in applicable(chain, target)))


class RetentionReplay:
    """Replay observed writes and expose only the surviving records to C2.

    Fact keys are evicted atomically: removing a newer version or retraction
    alone could accidentally revive an older value. The source stream is used
    only to replay writes and never to answer from evicted records.
    """

    def __init__(self, facts: tuple[Fact, ...], storage_bytes: int):
        self.storage_bytes = storage_bytes
        dated, undated = defaultdict(list), defaultdict(list)
        for fact in sorted(facts, key=lambda f: f.ordinal):
            if fact.observed_at:
                dated[fact.observed_at].append(fact)
            else:
                undated[fact.source_id].append(fact)
        # Match C2's observation rule: undated facts are available at any cutoff.
        self.batches = [(None, batch) for batch in undated.values()]
        self.batches.extend(sorted(dated.items()))
        # A record plus its JSON separator. For a nonempty list the two extra
        # separator bytes cancel the two enclosing bracket bytes.
        self.weights = {f.id: len(json.dumps(asdict(f), ensure_ascii=False).encode()) + 2 for f in facts}
        self.positions: dict[str, tuple[int, list[Fact], int, int]] = {}

    def _compact(self, facts: list[Fact], clock: str | None, policy: str) -> tuple[list[Fact], int]:
        groups = defaultdict(list)
        for fact in facts:
            groups[fact.key].append(fact)
        ranked = sorted(groups, key=lambda key: (_retention_priority(groups[key], clock, policy),
                        max((f.observed_at or '', f.ordinal) for f in groups[key]), key), reverse=True)
        remaining = self.storage_bytes
        kept = set()
        for key in ranked:
            size = sum(self.weights[f.id] for f in groups[key])
            if size <= remaining:
                remaining -= size
                kept.add(key)
        return [f for f in facts if f.key in kept], self.storage_bytes - remaining

    def at(self, cutoff: str | None, policy: str) -> tuple[list[Fact], int, int]:
        index, facts, size, seen = self.positions.get(policy, (0, [], 0, 0))
        if index and cutoff and (self.batches[index - 1][0] or '') > cutoff:
            index, facts, size, seen = 0, [], 0, 0
        while index < len(self.batches):
            clock, batch = self.batches[index]
            if clock and cutoff and clock > cutoff:
                break
            facts = facts + batch
            seen += len(batch)
            size += sum(self.weights[f.id] for f in batch)
            if size > self.storage_bytes:
                facts, size = self._compact(facts, clock, policy)
            index += 1
        self.positions[policy] = index, facts, size, seen
        return facts, max(2, size), seen - len(facts)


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
    evicted_records: int | None = None

    def audit(self):
        data = asdict(self)
        data.pop('text')
        if self.evicted_records is None:
            data.pop('evicted_records')
        return data


class MemoryBackend(Protocol):
    """A backend never receives gold answers, evidence labels, or mutable QA output."""
    def retrieve(self, query: str, plan: QueryPlan, condition: str, cutoff: str | None) -> MemoryView: ...


class FactCanvas:
    def __init__(self, history: History, facts: list[Fact], counter: TokenCounter,
                 memory_tokens=2048, top_k=8, raw_chunk_chars=4000, *, storage_bytes=None,
                 retrieval='standard'):
        self.history, self.facts, self.counter = history, tuple(facts), counter
        self.budget, self.top_k, self.raw_chunk_chars = memory_tokens, top_k, raw_chunk_chars
        if retrieval not in RETRIEVAL_MODES:
            raise ValueError('retrieval must be one of ' + ', '.join(RETRIEVAL_MODES))
        self.retrieval = retrieval
        validate_store_budget(storage_bytes)
        self.storage_bytes = storage_bytes
        self.replay: RetentionReplay | None = None
        if top_k < 1:
            raise ValueError('top_k must be positive')

    def _pinned_keys(self, groups, query, docs, keys, plan, target, date) -> list[tuple]:
        """R1: keys of up to 4 records C2 would show that are in force on `date`, then BM25 order."""
        def shown_by_c2(chain):
            return (f for f in (chain if plan.mode == 'history' else applicable(chain, target))
                    if f.operation != 'retract')

        current = sorted((f for key in keys for f in shown_by_c2(groups[key]) if in_force(f, date)),
                         key=recency, reverse=True)
        pinned = list(dict.fromkeys(f.key for f in current[:MAX_PINNED_RECORDS]))
        ranked = [keys[i] for i in rank(query, docs, [max(map(recency, groups[key])) for key in keys])]
        return (pinned + [key for key in ranked if key not in pinned])[:self.top_k]

    def retrieve(self, query: str, plan: QueryPlan, condition: str, cutoff: str | None) -> MemoryView:
        if condition not in CONDITIONS:
            raise ValueError(f'Unknown memory condition: {condition}')
        if self.retrieval != 'standard' and condition != 'C2' and condition not in RETENTION_CONDITIONS:
            raise ValueError(f'retrieval = "{self.retrieval}" is only defined for C2 conditions')
        cutoff = timestamp(cutoff)
        stored_bytes = None
        evicted_records = None
        if condition in RETENTION_CONDITIONS:
            if self.storage_bytes is None:
                raise ValueError('Retention conditions require storage_bytes')
            if self.replay is None:
                self.replay = RetentionReplay(self.facts, self.storage_bytes)
            facts, stored_bytes, evicted_records = self.replay.at(cutoff, condition)
            condition = 'C2'
        else:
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
            if self.retrieval == 'pinned':
                candidate_keys = self._pinned_keys(groups, query, docs, keys, plan, target, cutoff)
            else:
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
                if status:
                    row['status'] = status
                blocks.append((fact.id, json.dumps(row, ensure_ascii=False)))
        elif condition in {'raw_rag', 'recent', 'full_history'}:
            from .data import chunks
            sessions = [s for s in self.history.sessions if not cutoff or not s.observed_at or s.observed_at <= cutoff]
            raw = [(f'{s.id}:{i}', json.dumps({'source_id': s.id, 'observed_at': s.observed_at, 'text': part}, ensure_ascii=False))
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
        if stored_bytes is None:
            serial = json.dumps([asdict(f) if isinstance(f, Fact) else f for f in stored], ensure_ascii=False)
            stored_bytes = len(serial.encode())
        if condition == 'full_history':
            text, ids, dropped = '\n\n'.join(v for _, v in blocks), [k for k, _ in blocks], 0
        else:
            text, ids, dropped = pack_blocks(blocks, self.budget, self.counter)
        return MemoryView(text, ids, dropped, [list(k) for k in candidate_keys], self.counter.count(text),
                          len(stored), stored_bytes, condition != 'full_history', evicted_records)
