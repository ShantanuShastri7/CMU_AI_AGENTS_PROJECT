"""Export our benchmarks as history files in the shared memory harness's own format.

Format (one JSON object per line; the harness's `History.from_dict` / `load_histories` read it):
  {"id", "benchmark", "source", "sessions": [{"id", "text", "observed_at"}],
   "questions": [{"id", "text", "answers", "category", "date", "metric",
                  "evidence_ids", "stale_answers", "abstention"}]}
Dates are ISO strings or native LongMemEval timestamps. Question ids are unique across a file.
`answers` and `evidence_ids` are scoring-only fields in the harness and are never shown to a method.

Sets written:
  memora_<period>_<split>.jsonl   masked Memora probes (weekly, monthly, quarterly)
  lme_<split>.jsonl               masked LongMemEval-S probes
  uds_time_<split>.jsonl          scripted UDS-Time stream (one history per fact, one question per probe)
Each masked or control probe is a dated yes/no question about the earlier value. The session that replaces
the value, and every session dated on or after it, is absent from the history. Probes whose visible session
lists are identical share one history.
"""
import datetime as dt
import hashlib
import json
import math
import os

from . import masked, stream

YES_NO_TAIL = "Answer yes or no."
UDS_BASE = dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)
SESSION_FIELDS = {"id", "text", "observed_at"}
QUESTION_FIELDS = {"id", "text", "answers", "category", "date", "metric",
                   "evidence_ids", "stale_answers", "abstention"}
HISTORY_FIELDS = {"id", "benchmark", "sessions", "questions", "source"}


# ----------------------------------------------------------------------------- shared pieces

def yes_no_question(statement):
    return f"Is the following still true now? {statement} {YES_NO_TAIL}"


def question_row(qid, text, holds, category, date, evidence=()):
    return {"id": qid, "text": text, "answers": ["yes" if holds else "no"], "category": category,
            "date": date, "metric": "substring_exact_match", "evidence_ids": [str(e) for e in evidence],
            "stale_answers": [], "abstention": False}


def history_row(hid, benchmark, source, sessions, questions):
    return {"id": hid, "benchmark": benchmark, "source": source, "sessions": sessions, "questions": questions}


def _group_id(prefix, key):
    return prefix + "-" + hashlib.sha1(json.dumps(key).encode()).hexdigest()[:12]


def _merge_groups(groups):
    """groups: dict gid -> history dict whose questions get appended; returns list in first-seen order."""
    return list(groups.values())


# ----------------------------------------------------------------------------- Memora

def memora_session_text(sess):
    role = {"ai_agent": "assistant", "user_agent": "user"}
    return "\n".join(f"{role.get(t.get('speaker'), t.get('speaker', 'user'))}: {t.get('message', '')}"
                     for t in sess.get("conversation", []))


def memora_histories(root, period, split, recs, structured=False):
    """History dicts for the probe records of one period and split (records from data/masked/<period>.jsonl).

    structured=True writes each session as a JSON fact list from our own rules (see structured_sessions) for the
    harness's `structured` extraction path, so the canvas conditions run without an extractor model."""
    recs = [r for r in recs if r["split"] == split]
    cache = {}
    groups = {}
    for r in sorted(recs, key=lambda r: r["id"]):
        inp = r["input"]
        persona = r["persona"]
        if persona not in cache:
            sessions, _ = masked.load_persona(root, period, persona)
            cache[persona] = sessions
        sessions = cache[persona]
        vis = masked.visible_session_ids(sessions, inp)
        gid = _group_id(f"mem-{period}-{persona}", vis)
        if gid not in groups:
            keep = set(vis)
            sess_rows = structured_sessions(sessions, vis) if structured else [
                {"id": f"{s['session_id']:04d}", "text": memora_session_text(s), "observed_at": s["date"]}
                for s in sessions if s["session_id"] in keep]
            groups[gid] = history_row(gid, "masked-memora", f"memora/{period}/{persona}", sess_rows, [])
        groups[gid]["questions"].append(question_row(
            r["id"], yes_no_question(inp["statement"]), r["gold"]["holds"], r["gold"]["class"],
            inp["q_date"], [f"{inp['add_session']:04d}"]))
    return _merge_groups(groups)


# ----------------------------------------------------------------------------- LongMemEval

def lme_histories(data, split, recs):
    by_qid = {x["question_id"]: x for x in data}
    groups = {}
    for r in sorted((r for r in recs if r["split"] == split), key=lambda r: r["id"]):
        inp = r["input"]
        x = by_qid[r["persona"]]
        vis = list(inp["visible"])
        gid = _group_id(f"lme-{r['persona']}", vis)
        # Session ids are positions, not the upstream ids (those carry an answer_ prefix).
        sid_of = {i: f"s{i:04d}" for i in vis}
        if gid not in groups:
            sess = [{"id": sid_of[i], "observed_at": x["haystack_dates"][i],
                     "text": "\n".join(f"{m['role']}: {m['content']}" for m in x["haystack_sessions"][i])}
                    for i in vis]
            groups[gid] = history_row(gid, "masked-lme", "lme/" + r["persona"], sess, [])
        add_idx = x["haystack_session_ids"].index(inp["add_session"])
        groups[gid]["questions"].append(question_row(
            r["id"], yes_no_question(inp["statement"]), r["gold"]["holds"], r["gold"]["class"],
            inp["q_date"], [sid_of[add_idx]]))
    return _merge_groups(groups)


# ----------------------------------------------------------------------------- UDS-Time stream

def _ts(sec):
    return (UDS_BASE + dt.timedelta(seconds=int(sec))).isoformat()


def uds_histories(items, cfg, announce_text="Update: this is no longer true."):
    """One history per fact of the scripted stream.

    Sessions: the statement at t=0, each re-mention at its time, and, if the end is announced, a
    contradiction at the end time. Questions: one per probe delay. Times are whole seconds; the end time
    is rounded up and probe delays down, and gold is computed from the exported integers so the file is
    self-consistent. Fact lifetimes never appear in the file except through `answers`.
    """
    by_id = {it["id"]: it for it in items}
    out = []
    for f in stream.generate(items, cfg):
        it = by_id[f.item_id]
        sentence = it["sentence"]
        stmt = f'"{sentence}" (focus: "{it["predicate"]}")'
        life = math.inf if math.isinf(f.lifetime) else math.ceil(f.lifetime)
        sess = [{"id": "s0", "text": f"user: {sentence}", "observed_at": _ts(0)}]
        for k, r in enumerate(f.rementions):
            sess.append({"id": f"r{k + 1}", "text": f"user: {sentence}", "observed_at": _ts(math.floor(r))})
        if f.announced and not math.isinf(life):
            sess.append({"id": "end", "text": f"user: {announce_text} {sentence}", "observed_at": _ts(life)})
        qs = []
        for j, d in enumerate(f.probes):
            de = math.floor(d)
            qs.append(question_row(f"uds/{f.item_id}/p{j}", yes_no_question(stmt), de < life, "uds-time", _ts(de)))
        out.append(history_row(f"uds-{f.item_id}", "uds-time-stream", "uds/" + f.item_id, sess, qs))
    return out


# ----------------------------------------------------------------------------- writing and checking

def validate_history(h):
    """Schema check in our code; returns a list of problems (empty when fine)."""
    bad = []
    if set(h) != HISTORY_FIELDS:
        bad.append(f"history fields {sorted(set(h) ^ HISTORY_FIELDS)}")
    if not h.get("sessions") or not h.get("questions"):
        bad.append("empty sessions or questions")
    ids = [s.get("id") for s in h.get("sessions", [])]
    if len(set(ids)) != len(ids):
        bad.append("duplicate session id")
    for s in h.get("sessions", []):
        if set(s) != SESSION_FIELDS or not isinstance(s["text"], str) or not s["observed_at"]:
            bad.append(f"session {s.get('id')}")
    for q in h.get("questions", []):
        if set(q) != QUESTION_FIELDS or not q["answers"] or q["answers"][0] not in ("yes", "no") or not q["date"]:
            bad.append(f"question {q.get('id')}")
        if any(e not in ids for e in q.get("evidence_ids", [])):
            bad.append(f"evidence not in history for {q.get('id')}")
    return bad


def write_set(path, histories, meta):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    problems = [(h["id"], p) for h in histories for p in validate_history(h)]
    if problems:
        raise ValueError(f"schema problems in {path}: {problems[:3]}")
    qids = [q["id"] for h in histories for q in h["questions"]]
    if len(qids) != len(set(qids)):
        raise ValueError("duplicate question ids in " + path)
    with open(path, "w") as f:
        for h in histories:
            f.write(json.dumps(h, ensure_ascii=False) + "\n")
    info = {**meta, "file": os.path.basename(path), "histories": len(histories), "questions": len(qids),
            "sessions": sum(len(h["sessions"]) for h in histories),
            "masked_questions": sum(1 for h in histories for q in h["questions"] if q["answers"] == ["no"]),
            "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest()}
    with open(path + ".manifest.json", "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
    return info


# ----------------------------------------------------------------------------- offline fixture (demo only)

def structured_attribute(key):
    return "mem-" + hashlib.sha1(json.dumps(key, default=list).encode()).hexdigest()[:12]


def structured_sessions(sessions, ids):
    """Fixture sessions for the harness's `structured` extraction path (no model).

    Each visible session becomes a JSON fact list built from our own rules (`masked.render_add`,
    `replace_event`, `goal_event`): an add is one `add` fact; a visible update or delete is one `retract`
    per open memory with that key. Conversation text is not parsed. The harness's "quote" is the
    attribute string, which is present verbatim in the session text.
    """
    keep = set(ids)
    open_by_key, out = {}, []
    for s in sessions:
        if s["session_id"] > max(keep):
            break
        facts = []
        r = masked.render_add(s) if s["operation"] == "add" else None
        if r is not None:
            key, text, _, _ = r
            if s["session_id"] in keep:
                facts.append({"entity": "user", "attribute": structured_attribute(key), "value": text,
                              "quote": structured_attribute(key), "operation": "add"})
            open_by_key.setdefault(key, []).append(text)
        else:
            ev = masked.replace_event(s) or masked.goal_event(s)
            if ev is not None:
                key = ev[0]
                for text in open_by_key.pop(key, []):
                    if s["session_id"] in keep:
                        facts.append({"entity": "user", "attribute": structured_attribute(key), "value": text,
                                      "quote": structured_attribute(key), "operation": "retract"})
        if s["session_id"] in keep:
            out.append({"id": f"{s['session_id']:04d}", "observed_at": s["date"],
                        "text": json.dumps({"facts": facts}, ensure_ascii=False)})
    return out
