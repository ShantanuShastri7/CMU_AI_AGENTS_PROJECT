"""Masked-update probes: build (memory statement, add date, question date) units with a hidden replacement.

A memory is an `add` session. If a later session updates or deletes it, the memory is masked:
that session and every session dated on or after it are hidden from every method, and the probe
asks whether the earlier value still holds at the question date (gold: no). Controls are memories
never replaced before the question date, matched within +-50% of the masked memory's gap
(gap = question date minus add date) inside the same persona and period (Memora) or the same pool
(LongMemEval). A control's hide date is its add date plus the matched masked memory's replacement
gap, so both classes hide the same elapsed time.

Record layout (one JSON object per probe):
  input : the only fields a method may read (statement, kind, cls, dates, visible-history pointer, token counts)
  gold  : label and endpoint information; never passed to a method
  meta  : bookkeeping (pair id, hide date, gap, band); never passed to a method
`method_input(rec)` returns the input dict and nothing else.

Memora layout expected: <root>/<period>/<persona>/conversations/session_NNNN.json and
evaluation_questions_<persona>.json (only its question_date is read; evidence fields are never read).
Visible history in Memora = sessions with id <= input["visible_upto"] plus the add session itself.
In LongMemEval it is the explicit list input["visible"] of haystack indices.
"""
import datetime as dt
import glob
import json
import math
import os
import random

SEED = 1768
BANDS = [(1, 3), (4, 7), (8, 14), (15, 30), (31, 60), (61, 120), (121, 10 ** 6)]
BAND_NAMES = ["1-3", "4-7", "8-14", "15-30", "31-60", "61-120", ">120"]
INPUT_FIELDS = ("statement", "kind", "cls", "add_date", "q_date", "add_session",
                "visible_upto", "visible", "history_tokens", "statement_tokens")
MATCH_TOL = 0.5


def split_personas(names, seed=SEED):
    """Sort, shuffle with random.Random(seed), first five dev, rest test."""
    names = sorted(names)
    random.Random(seed).shuffle(names)
    return names[:5], names[5:]


def split_ids(ids, seed=SEED):
    """Sort, shuffle with random.Random(seed), first ceil(n/2) dev, rest test (LongMemEval)."""
    ids = sorted(ids)
    random.Random(seed).shuffle(ids)
    k = math.ceil(len(ids) / 2)
    return ids[:k], ids[k:]


def band_of(gap_days):
    g = int(math.floor(gap_days))
    for i, (lo, hi) in enumerate(BANDS):
        if g <= hi:
            return i
    return len(BANDS) - 1


def est_tokens(text):
    return int(math.ceil(len(text) / 4.0))


def method_input(rec):
    """The only part of a record a method may see."""
    return {k: rec["input"][k] for k in INPUT_FIELDS if k in rec["input"]}


def _words(s):
    return str(s).replace("_", " ")


def _day(s):
    return dt.date.fromisoformat(s)


# ----------------------------------------------------------------------------- Memora rendering

def render_add(sess):
    """(key, statement, kind, head word) for an add session, or None if not a memory."""
    od = sess["operation_details"]
    st = sess["session_type"]
    if st == "preference":
        pref = od["preference"]
        verb = "likes" if pref == "like" else "dislikes"
        return (("pref", od["subcategory"], od["item"]),
                f"The user {verb} {od['item']} ({_words(od['subcategory'])}).",
                "preference", "like" if pref == "like" else "dislike")
    if st == "goal":
        if od.get("actual_operation") != "add":
            return None
        return (("goal", od["subcategory"]),
                f"The user's {_words(od['subcategory'])} goal is {od['item']}.", "goal", "aim")
    if st == "activity":
        it = od["item"]
        cat = od.get("category")
        if isinstance(it, str):
            cd = od.get("content_data", {})
            first = next((v for v in cd.values() if isinstance(v, str)), "")
            return (("doc", it), f"The user's draft {_words(it)}: {first[:300]}", "document", "write")
        if cat == "food_expenses":
            return (("act", cat, _item_key(it)),
                    f"The user spent ${it['amount']:.2f} on {_words(it['expense_type'])} on {it['created_at']}.",
                    cat, "spend")
        if cat == "step_tracker":
            return (("act", cat, _item_key(it)),
                    f"The user walked {it['step_count']} steps ({_words(it['activity_type'])}) on {it['created_at']}.",
                    cat, "walk")
        if cat == "todo_list":
            head = it["description"].split()[0].lower() if it["description"].split() else "do"
            return (("act", cat, _item_key(it)),
                    f"The user has a {_words(it['task_type'])} to-do: {it['description']}.", cat, head)
        if cat == "calendar_event":
            return (("cal", it["event_name"], it["event_type"], it["created_at"]),
                    f"The user's calendar has {it['event_name']} ({_words(it['event_type'])}), "
                    f"{it['date']}, added {it['created_at']}.", cat, "schedule")
        body = ", ".join(f"{k} {v}" for k, v in sorted(it.items()))
        return (("act", cat, _item_key(it)), f"The user logged in {_words(cat)}: {body}.", str(cat), "log")
    return None


def _item_key(it):
    return json.dumps(it, sort_keys=True)


def replace_event(sess):
    """(key, op) if this session replaces an earlier memory, else None."""
    od = sess["operation_details"]
    st, op = sess["session_type"], sess["operation"]
    if op not in ("update", "delete"):
        return None
    if st == "preference":
        if op == "delete":
            return ("pref", od["subcategory"], od["item"]), op
        if od.get("update_type") == "value_update":
            return ("pref", od["subcategory"], od["old_item"]), op
        return ("pref", od["subcategory"], od["item"]), op
    if st == "goal":
        return None
    if st == "activity":
        it = od["item"]
        cat = od.get("category")
        if isinstance(it, str):
            return ("doc", it), op
        if cat == "calendar_event":
            return ("cal", it["event_name"], it["event_type"], it["created_at"]), op
        return ("act", cat, _item_key(it)), op
    return None


def goal_event(sess):
    """A goal session with actual_operation update that changes the value replaces the open goal."""
    od = sess["operation_details"]
    if sess["session_type"] == "goal" and od.get("actual_operation") == "update":
        if od.get("old_value") != od.get("item"):
            return ("goal", od["subcategory"]), "update"
    return None


_KIND_HEAD = {"food_expenses": "spend", "step_tracker": "walk", "calendar_event": "schedule",
              "document": "write", "goal": "aim"}


def head_word(inp):
    """Head word of a rendered statement from its input fields alone (None if the kind is unknown)."""
    kind, text = inp["kind"], inp["statement"]
    if kind == "preference":
        return "like" if text.startswith("The user likes ") else "dislike"
    if kind == "todo_list":
        words = text.split("to-do: ", 1)[-1].split()
        return words[0].lower() if words else "do"
    return _KIND_HEAD.get(kind)


def session_text(sess):
    return " ".join(t.get("message", "") for t in sess.get("conversation", []))


def load_persona(root, period, persona):
    base = os.path.join(root, period, persona)
    sessions = []
    for f in sorted(glob.glob(os.path.join(base, "conversations", "session_*.json"))):
        sessions.append(json.load(open(f)))
    sessions.sort(key=lambda s: s["session_id"])
    qs = json.load(open(os.path.join(base, f"evaluation_questions_{persona}.json")))
    qdates = sorted({q["question_date"] for k in qs["questions"] for q in qs["questions"][k]})
    return sessions, qdates


def extract_memories(sessions, q_date):
    """Walk sessions in order; return (memories, counters).

    memory: dict(sid, date, key, statement, kind, cls, head, replace_sid, replace_date, op)
    Replacement: the first later update/delete with the same key closes every open memory with that key.
    A second add of a key that is still open is a duplicate: both are dropped as ambiguous.
    """
    q = _day(q_date)
    open_by_key = {}
    mems = []
    cnt = {"adds": 0, "duplicate_adds": 0, "orphan_events": 0, "same_day_replace": 0,
           "events_after_q": 0, "created_at_mismatch": 0}
    for s in sessions:
        d = _day(s["date"])
        if d > q:
            cnt["events_after_q"] += 1
            continue
        r = render_add(s) if s["operation"] == "add" else None
        if r is not None:
            key, text, kind, head = r
            cnt["adds"] += 1
            od = s["operation_details"]
            if isinstance(od.get("item"), dict) and "created_at" in od["item"] and od["item"]["created_at"] != s["date"]:
                cnt["created_at_mismatch"] += 1
            m = {"sid": s["session_id"], "date": s["date"], "key": key, "statement": text, "kind": kind,
                 "cls": s["session_type"], "head": head, "replace_sid": None, "replace_date": None,
                 "op": None, "ambiguous": False}
            if open_by_key.get(key):
                cnt["duplicate_adds"] += 1
                m["ambiguous"] = True
                for o in open_by_key[key]:
                    o["ambiguous"] = True
            open_by_key.setdefault(key, []).append(m)
            mems.append(m)
            continue
        ev = replace_event(s) or goal_event(s)
        if ev is not None:
            key, op = ev
            opened = open_by_key.get(key)
            if not opened:
                cnt["orphan_events"] += 1
                continue
            for m in opened:
                m["replace_sid"], m["replace_date"], m["op"] = s["session_id"], s["date"], op
                if m["replace_date"] == m["date"]:
                    cnt["same_day_replace"] += 1
            open_by_key[key] = []
    return mems, cnt


def classify(mems, q_date):
    """Split memories into masked, control and excluded (with a reason)."""
    q = _day(q_date)
    masked, controls, excluded = [], [], []
    for m in mems:
        add = _day(m["date"])
        if m["ambiguous"]:
            excluded.append((m, "duplicate_key"))
        elif add >= q:
            excluded.append((m, "added_on_question_date"))
        elif m["replace_date"] is None:
            controls.append(m)
        elif _day(m["replace_date"]) < q:
            masked.append(m)
        else:
            excluded.append((m, "replaced_on_or_after_question_date"))
    return masked, controls, excluded


def match_pairs(masked, controls, q, gap_of, rgap_of, ctrl_ok):
    """One-to-one matching of each masked item to a control within +-50% of its gap.

    gap_of(x) -> gap in days to q; rgap_of(m) -> replacement gap in days; ctrl_ok(c, m) -> bool
    (hide date of the control must stay before q). Masked items are taken in order of fewest candidates;
    each takes the free candidate with the nearest gap (ties: lower key). Returns (pairs, n_with_candidate).
    """
    cands = {}
    for i, m in enumerate(masked):
        g = gap_of(m)
        lo, hi = g * (1 - MATCH_TOL), g * (1 + MATCH_TOL)
        cands[i] = [j for j, c in enumerate(controls) if lo <= gap_of(c) <= hi and ctrl_ok(c, m)]
    order = sorted(range(len(masked)), key=lambda i: (len(cands[i]), i))
    used, pairs = set(), []
    for i in order:
        g = gap_of(masked[i])
        free = [j for j in cands[i] if j not in used]
        if not free:
            continue
        j = min(free, key=lambda j: (abs(gap_of(controls[j]) - g), j))
        used.add(j)
        pairs.append((i, j))
    return pairs, sum(1 for i in cands if cands[i])


def visible_upto(sessions, hide_date):
    """Largest session id with date strictly before hide_date (None if none)."""
    h = _day(hide_date)
    last = None
    for s in sessions:
        if _day(s["date"]) < h:
            last = s["session_id"]
    return last


def visible_session_ids(sessions, inp):
    """Session ids a method may read for one probe."""
    if "visible" in inp:
        return list(inp["visible"])
    ids = {s["session_id"] for s in sessions if inp["visible_upto"] is not None and s["session_id"] <= inp["visible_upto"]}
    ids.add(inp["add_session"])
    return sorted(ids)


def build_persona(root, period, persona, split):
    """All probe records (matched pairs) plus counts for one persona timeline."""
    sessions, qdates = load_persona(root, period, persona)
    q_date = qdates[-1]
    assert len(qdates) == 1, (period, persona, qdates)
    q = _day(q_date)
    mems, cnt = extract_memories(sessions, q_date)
    masked, controls, excluded = classify(mems, q_date)
    stok, cum, tot = {}, {}, 0
    for s in sessions:
        stok[s["session_id"]] = est_tokens(session_text(s))
    for s in sessions:
        tot += stok[s["session_id"]]
        cum[s["session_id"]] = tot

    def gap_of(m):
        return (q - _day(m["date"])).days

    def rgap(m):
        return (_day(m["replace_date"]) - _day(m["date"])).days

    def ctrl_ok(c, m):
        return _day(c["date"]) + dt.timedelta(days=rgap(m)) < q

    pairs, n_with = match_pairs(masked, controls, q, gap_of, rgap, ctrl_ok)
    matched_m = {i for i, _ in pairs}
    recs = []

    def make(m, cls_label, hide, partner, pair_id, matched):
        vu = visible_upto(sessions, hide.isoformat())
        ht = (cum[vu] if vu is not None else 0)
        if vu is None or m["sid"] > vu:
            ht += stok[m["sid"]]
        gap = gap_of(m)
        return {
            "id": f"{period}/{persona}/{m['sid']:04d}", "set": period, "persona": persona, "split": split,
            "input": {"statement": m["statement"], "kind": m["kind"], "cls": m["cls"], "add_date": m["date"],
                      "q_date": q_date, "add_session": m["sid"], "visible_upto": vu, "history_tokens": ht,
                      "statement_tokens": est_tokens(m["statement"])},
            "gold": {"holds": 0 if cls_label == "masked" else 1, "class": cls_label, "operation": m["op"],
                     "replace_date": m["replace_date"], "replace_session": m["replace_sid"]},
            "meta": {"pair_id": pair_id, "partner": partner, "hide_date": hide.isoformat(), "gap_days": gap,
                     "band": band_of(gap), "matched": matched, "head": m["head"]},
        }

    for i, j in pairs:
        m, c = masked[i], controls[j]
        pid = f"{period}/{persona}/{m['sid']:04d}"
        hm = _day(m["replace_date"])
        hc = _day(c["date"]) + dt.timedelta(days=rgap(m))
        recs.append(make(m, "masked", hm, f"{period}/{persona}/{c['sid']:04d}", pid, True))
        r = make(c, "control", hc, pid, pid, True)
        r["meta"]["pair_gap_days"] = gap_of(m)
        r["meta"]["pair_band"] = band_of(gap_of(m))
        recs[-1]["meta"]["pair_gap_days"] = gap_of(m)
        recs[-1]["meta"]["pair_band"] = band_of(gap_of(m))
        recs.append(r)
    counts = {"memories": len(mems), "masked": len(masked), "controls_pool": len(controls),
              "excluded": {}, "masked_with_control": n_with, "pairs": len(pairs),
              "deletes": sum(1 for m in masked if m["op"] == "delete"),
              "updates": sum(1 for m in masked if m["op"] == "update"),
              "unmatched_masked": [(masked[i]["sid"], band_of(gap_of(masked[i]))) for i in range(len(masked)) if i not in matched_m],
              "masked_gaps": [gap_of(m) for m in masked], "masked_bands": [band_of(gap_of(m)) for m in masked],
              "masked_ops": [m["op"] for m in masked], "masked_cls": [m["cls"] for m in masked],
              "pair_bands": [band_of(gap_of(masked[i])) for i, _ in pairs],
              "pair_ops": [masked[i]["op"] for i, _ in pairs],
              "controls_gaps": [gap_of(c) for c in controls], "controls_cls": [c["cls"] for c in controls]}
    for _, why in excluded:
        counts["excluded"][why] = counts["excluded"].get(why, 0) + 1
    counts.update(cnt)
    return recs, counts


# ----------------------------------------------------------------------------- LongMemEval

def parse_lme_date(s):
    day, rest = s.split(" (")[0], s.split(") ")[1]
    return dt.datetime.strptime(day + " " + rest, "%Y/%m/%d %H:%M")


def lme_flagged_text(session):
    return " ".join(t["content"] for t in session if t.get("role") == "user" and t.get("has_answer"))


def lme_items(data):
    """(masked, controls) candidate lists from the cleaned LongMemEval-S list.

    masked: knowledge-update, exactly two evidence sessions, both before the question time; the earlier
            session's flagged user turns are the old statement; the later session's time is the hide time.
    controls: single-session-user / single-session-preference questions with exactly one evidence session
            before the question time and a flagged user turn.
    """
    masked, controls = [], []
    for x in data:
        dates = dict(zip(x["haystack_session_ids"], x["haystack_dates"]))
        idx = {sid: i for i, sid in enumerate(x["haystack_session_ids"])}
        q = parse_lme_date(x["question_date"])
        ev = x["answer_session_ids"]
        ts = [parse_lme_date(dates[e]) for e in ev]
        if x["question_type"] == "knowledge-update" and len(ev) == 2 and all(t < q for t in ts):
            order = sorted(range(2), key=lambda k: (ts[k], k))
            a, b = ev[order[0]], ev[order[1]]
            text = lme_flagged_text(x["haystack_sessions"][idx[a]])
            if text:
                masked.append({"qid": x["question_id"], "x": x, "add": a, "add_t": ts[order[0]], "rep": b,
                               "rep_t": ts[order[1]], "q": q, "statement": text[:500]})
        elif x["question_type"] in ("single-session-user", "single-session-preference") and len(ev) == 1 and ts[0] < q:
            text = lme_flagged_text(x["haystack_sessions"][idx[ev[0]]])
            if text:
                controls.append({"qid": x["question_id"], "x": x, "add": ev[0], "add_t": ts[0], "q": q,
                                 "statement": text[:500]})
    return masked, controls


def lme_visible(x, hide_t, add_sid):
    out = []
    for i, (sid, d) in enumerate(zip(x["haystack_session_ids"], x["haystack_dates"])):
        if parse_lme_date(d) < hide_t or sid == add_sid:
            out.append(i)
    return out


def lme_history_tokens(x, visible):
    return sum(est_tokens(" ".join(t["content"] for t in x["haystack_sessions"][i])) for i in visible)


def build_lme(data, seed=SEED):
    """Probe records for LongMemEval: pairs matched across questions (no persona); split by question id."""
    masked, controls = lme_items(data)
    dev_m, _ = split_ids([m["qid"] for m in masked], seed)
    dev_c, _ = split_ids([c["qid"] for c in controls], seed)
    dev_m, dev_c = set(dev_m), set(dev_c)
    recs = []
    counts = {"knowledge_update_total": sum(1 for x in data if x["question_type"] == "knowledge-update"),
              "masked_usable": len(masked), "controls_pool": len(controls)}
    for part in ("dev", "test"):
        M = [m for m in masked if (m["qid"] in dev_m) == (part == "dev")]
        C = [c for c in controls if (c["qid"] in dev_c) == (part == "dev")]

        def gap_of(o):
            return (o["q"] - o["add_t"]).total_seconds() / 86400.0

        def rgap(m):
            return (m["rep_t"] - m["add_t"]).total_seconds() / 86400.0

        def ctrl_ok(c, m):
            return c["add_t"] + (m["rep_t"] - m["add_t"]) < c["q"]

        pairs, n_with = match_pairs(M, C, None, gap_of, rgap, ctrl_ok)
        counts[part] = {"masked": len(M), "controls_pool": len(C), "masked_with_control": n_with, "pairs": len(pairs),
                        "masked_gaps": [gap_of(m) for m in M], "pair_bands": [band_of(gap_of(M[i])) for i, _ in pairs]}

        def make(o, label, hide_t, pair_id, partner, pgap):
            vis = lme_visible(o["x"], hide_t, o["add"])
            g = gap_of(o)
            return {"id": f"lme/{o['qid']}", "set": "lme", "persona": o["qid"], "split": part,
                    "input": {"statement": o["statement"], "kind": "unknown", "cls": "unknown",
                              "add_date": o["add_t"].isoformat(), "q_date": o["q"].isoformat(),
                              "add_session": o["add"], "visible": vis,
                              "history_tokens": lme_history_tokens(o["x"], vis),
                              "statement_tokens": est_tokens(o["statement"])},
                    "gold": {"holds": 0 if label == "masked" else 1, "class": label,
                             "operation": "update" if label == "masked" else None,
                             "replace_date": o["rep_t"].isoformat() if label == "masked" else None,
                             "replace_session": o.get("rep")},
                    "meta": {"pair_id": pair_id, "partner": partner, "hide_date": hide_t.isoformat(), "gap_days": g,
                             "band": band_of(g), "matched": True, "pair_gap_days": pgap, "pair_band": band_of(pgap)}}

        for i, j in pairs:
            m, c = M[i], C[j]
            pid = f"lme/{m['qid']}"
            pg = gap_of(m)
            recs.append(make(m, "masked", m["rep_t"], pid, f"lme/{c['qid']}", pg))
            recs.append(make(c, "control", c["add_t"] + (m["rep_t"] - m["add_t"]), pid, pid, pg))
    return recs, counts
