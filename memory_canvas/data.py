from __future__ import annotations

from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import random
import re

from .types import History, Question, Session, digest, timestamp


def read_json(path: str | Path) -> list:
    path = Path(path)
    if path.suffix == ".jsonl":
        # JSONL records are separated by physical newlines. str.splitlines()
        # also splits legal Unicode characters inside JSON strings (e.g.
        # U+0085 and U+2028), corrupting real LongMemEval histories.
        with path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
    data = json.loads(path.read_text())
    return data if isinstance(data, list) else [data]


def write_histories(histories: list[History], path: str | Path, provenance: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(h.to_dict(), ensure_ascii=False) + "\n" for h in histories))
    meta = {**provenance, "content_sha256": digest([h.to_dict() for h in histories]),
            "histories": len(histories), "questions": sum(len(h.questions) for h in histories)}
    path.with_suffix(path.suffix + ".manifest.json").write_text(json.dumps(meta, indent=2))


def load_histories(path: str | Path) -> list[History]:
    histories = [History.from_dict(x) for x in read_json(path)]
    qids = [q.id for h in histories for q in h.questions]
    if len(qids) != len(set(qids)):
        raise ValueError("Duplicate question IDs; prepare each benchmark selection separately")
    if len({h.id for h in histories}) != len(histories):
        raise ValueError("Duplicate history IDs")
    for h in histories:
        if not h.sessions or not h.questions:
            raise ValueError("Empty history/questions")
        for s in h.sessions:
            s.observed_at = timestamp(s.observed_at)
        # The cleaned release can reuse a source conversation at different
        # observation dates. Preserve both dated observations; source ID alone
        # is not a unique observation key.
        if len({(s.id, s.observed_at) for s in h.sessions}) != len(h.sessions):
            raise ValueError("Duplicate source observation (session ID and timestamp)")
        for q in h.questions:
            q.date = timestamp(q.date)
    return histories


def context_accounting(histories: list[History]) -> dict:
    """Separate source-label histories from actual dated context/ingestion streams.

    Clustering ignores arbitrary source IDs. Logical ingestion sharing requires
    identical IDs too, because those are included in the extraction requests.
    """
    contexts, ingestions, history_contexts, history_ingestions, question_contexts = {}, {}, {}, {}, {}
    for h in histories:
        context_id = 'ctx-' + digest([{'text': s.text, 'observed_at': s.observed_at} for s in h.sessions])[:24]
        ingestion_id = 'ingest-' + digest([asdict(s) for s in h.sessions])[:24]
        context = contexts.setdefault(context_id, {'history_ids': [], 'questions': 0})
        context['history_ids'].append(h.id)
        context['questions'] += len(h.questions)
        ingestion = ingestions.setdefault(ingestion_id, {'history_ids': [], 'questions': 0, 'context_id': context_id})
        ingestion['history_ids'].append(h.id)
        ingestion['questions'] += len(h.questions)
        history_contexts[h.id], history_ingestions[h.id] = context_id, ingestion_id
        for q in h.questions:
            question_contexts[q.id] = context_id
    return {'version': 'exact-context-accounting-v1', 'context_groups': contexts, 'ingestion_groups': ingestions,
            'history_context_ids': history_contexts, 'history_ingestion_ids': history_ingestions,
            'question_context_ids': question_contexts}


def longmemeval(rows: list[dict]) -> list[History]:
    grouped: dict[str, History] = {}
    for row in rows:
        raw_sessions, ids, dates = row["haystack_sessions"], row["haystack_session_ids"], row["haystack_dates"]
        if not (len(raw_sessions) == len(ids) == len(dates)):
            raise ValueError("LongMemEval history/date/id lengths differ")
        sessions = []
        for raw, sid, date in zip(raw_sessions, ids, dates):
            # Explicit allowlist strips has_answer and all other gold metadata.
            text = "\n".join(f"{m['role']}: {m['content']}" for m in raw)
            sessions.append(Session(str(sid), text, timestamp(date)))
        sessions.sort(key=lambda s: (s.observed_at or "", s.id))
        hid = "lme-" + digest([asdict(s) for s in sessions])[:20]
        history = grouped.setdefault(hid, History(hid, "longmemeval", sessions, [], "cleaned-S"))
        answer = row["answer"]
        history.questions.append(Question(str(row["question_id"]), row["question"],
            answer if isinstance(answer, list) else [str(answer)], row["question_type"],
            timestamp(row.get("question_date")), "longmemeval_judge_required",
            list(map(str, row.get("answer_session_ids", []))), [], str(row["question_id"]).endswith("_abs")))
    return list(grouped.values())


def chunks(text: str, limit: int) -> list[str]:
    if limit < 100:
        raise ValueError("chunk_chars must be >=100")
    out = []
    while len(text) > limit:
        split = text.rfind("\n", 0, limit)
        if split < limit // 2:
            split = text.rfind(" ", 0, limit)
        if split <= 0:
            split = limit
        out.append(text[:split])
        text = text[split:].lstrip("\n ")
    if text.strip():
        out.append(text)
    return out


def mab(rows: list[dict], source_regex: str, context_regex: str | None = None,
        chunk_chars: int = 4000) -> list[History]:
    out = []
    for row in rows:
        meta = row.get("metadata") or {}
        source = meta.get("source", "")
        if not re.search(source_regex, source, re.I):
            continue
        if context_regex and not re.search(context_regex, source, re.I):
            continue
        context = row["context"]
        hid = "mab-" + digest({"source": source, "context": context})[:20]
        qtexts, answers = row["questions"], row["answers"]
        if len(qtexts) != len(answers):
            raise ValueError("MAB question/answer lengths differ")
        questions = []
        for i, (qtext, ans) in enumerate(zip(qtexts, answers)):
            qids = meta.get("qa_pair_ids") or []
            qid = str(qids[i]) if i < len(qids) else str(i)
            questions.append(Question(f"{hid}:{qid}", qtext,
                list(map(str, ans)) if isinstance(ans, list) else [str(ans)], source,
                metric="substring_exact_match"))
        # Only context is ingested. metadata.previous_events/keypoints/answers are not.
        sessions = [Session(f"chunk-{i:05d}", text) for i, text in enumerate(chunks(context, chunk_chars))]
        out.append(History(hid, "memoryagentbench", sessions, questions, source))
    if not out:
        raise ValueError("No MAB sources match; use 'sources' to inspect metadata.source first")
    return out


def select(histories: list[History], ids: set[str] | None = None, limit: int | None = None,
           seed: int = 42) -> list[History]:
    eligible = [(h.id, q) for h in histories for q in h.questions if ids is None or q.id in ids]
    if ids is not None and ids - {q.id for _, q in eligible}:
        raise ValueError("Selection manifest contains question IDs absent from the dataset")
    if limit is not None:
        if limit < 1:
            raise ValueError("limit must be positive")
        # Round-robin across categories to avoid taking only the first task type.
        by_category: dict[str, list] = {}
        rng = random.Random(seed)
        for pair in eligible:
            by_category.setdefault(pair[1].category, []).append(pair)
        for group in by_category.values():
            rng.shuffle(group)
        chosen = []
        while len(chosen) < limit and any(by_category.values()):
            for category in sorted(by_category):
                if by_category[category] and len(chosen) < limit:
                    chosen.append(by_category[category].pop())
        eligible = chosen
    keep = {q.id for _, q in eligible}
    return [History(h.id, h.benchmark, h.sessions, [q for q in h.questions if q.id in keep], h.source)
            for h in histories if any(q.id in keep for q in h.questions)]


def source_counts(rows: list[dict]) -> dict:
    return dict(Counter((r.get("metadata") or {}).get("source", "") for r in rows))
