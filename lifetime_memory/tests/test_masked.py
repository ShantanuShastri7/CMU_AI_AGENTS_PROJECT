import datetime as dt
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import masked, masked_eval

SENTINEL = "ZZ-SENTINEL-EVIDENCE"
ROOT = os.path.join(os.path.dirname(__file__), "..")


def _sess(sid, date, st, op, od, msg="hello"):
    return {"session_id": sid, "date": date, "persona": "p", "session_type": st, "operation": op,
            "operation_details": od, "conversation": [{"turn": 1, "speaker": "user", "message": msg}]}


def _pref(item, sub="actors"):
    return {"item": item, "preference": "like", "subcategory": sub}


def _exp(n, day):
    return {"item": {"expense_type": "coffee", "amount": float(n), "created_at": day}, "category": "food_expenses"}


def _todo(desc, day):
    return {"item": {"task_type": "work_tasks", "description": desc, "created_at": day}, "category": "todo_list"}


@pytest.fixture
def root(tmp_path):
    """One persona, 20 days. Todos and preferences get replaced; expenses are never replaced."""
    d0 = dt.date(2025, 6, 1)

    def day(i):
        return (d0 + dt.timedelta(days=i)).isoformat()
    S, n = [], 0

    def add(i, st, op, od, msg="hello"):
        nonlocal n
        n += 1
        S.append(_sess(n, day(i), st, op, od, msg))
        return n
    for i in range(0, 12):
        add(i, "activity", "add", _exp(i + 1, day(i)), f"coffee {i}")
    for i in range(0, 8):
        add(i, "activity", "add", _todo(f"Review item {i}", day(i)), f"todo {i}")
    add(0, "preference", "add", _pref("Alpha"))
    add(1, "preference", "add", _pref("Beta"))
    add(10, "activity", "delete", _todo("Review item 0", day(0)), "MASKED-DELETE-0")
    add(13, "activity", "delete", _todo("Review item 1", day(1)), "MASKED-DELETE-1")
    add(15, "preference", "delete", _pref("Alpha"), "MASKED-PREF-DELETE")
    add(2, "activity", "add", _exp(99, day(2)), "late filler")
    for i in range(12, 20):
        add(i, "no_memory", None, {}, f"filler {i}")
    S.sort(key=lambda s: (s["date"], s["session_id"]))
    for k, s in enumerate(S, 1):
        s["session_id"] = k
    base = tmp_path / "weekly" / "p"
    (base / "conversations").mkdir(parents=True)
    for s in S:
        (base / "conversations" / f"session_{s['session_id']:04d}.json").write_text(json.dumps(s))
    q = {"persona": "p", "date_range": {}, "questions": {"remembering": [
        {"question_id": "a", "question": "x", "question_date": day(19),
         "memory_evidence": {"v": SENTINEL}, "forgetting_evidence": {"v": SENTINEL}, "evaluation": SENTINEL}]}}
    (base / "evaluation_questions_p.json").write_text(json.dumps(q))
    return str(tmp_path)


def test_split_rule_is_the_written_one():
    names = ["academic_researcher", "business_executive", "content_writer", "creative_designer", "financial_analyst",
             "management_consultant", "marketing_manager", "sales_manager", "software_engineer", "startup_founder"]
    dev, test = masked.split_personas(names)
    assert dev == ["software_engineer", "management_consultant", "creative_designer", "content_writer", "academic_researcher"]
    assert sorted(dev + test) == sorted(names) and not set(dev) & set(test)
    assert masked.split_personas(list(reversed(names))) == (dev, test)


def test_masked_and_controls_found(root):
    recs, cnt = masked.build_persona(root, "weekly", "p", "dev")
    cls = [r["gold"]["class"] for r in recs]
    assert cls.count("masked") == cls.count("control") == cnt["pairs"] >= 3
    ops = {r["gold"]["operation"] for r in recs if r["gold"]["class"] == "masked"}
    assert ops == {"delete"}
    assert all(r["gold"]["replace_date"] is None for r in recs if r["gold"]["class"] == "control")


def test_q_after_hide_and_hidden_session_absent(root):
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    sessions, _ = masked.load_persona(root, "weekly", "p")
    byid = {s["session_id"]: s for s in sessions}
    for r in recs:
        h = dt.date.fromisoformat(r["meta"]["hide_date"])
        assert dt.date.fromisoformat(r["input"]["q_date"]) > h
        vis = masked.visible_session_ids(sessions, r["input"])
        for sid in vis:
            if sid != r["input"]["add_session"]:
                assert dt.date.fromisoformat(byid[sid]["date"]) < h
        if r["gold"]["class"] == "masked":
            assert r["gold"]["replace_session"] not in vis
            # every later session is also hidden
            assert all(sid <= r["input"]["add_session"] or byid[sid]["date"] < r["gold"]["replace_date"] for sid in vis)
            txt = " ".join(masked.session_text(byid[s]) for s in vis)
            assert masked.session_text(byid[r["gold"]["replace_session"]]) not in txt


def test_controls_and_masked_share_the_visible_history_rule(root):
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    by = {}
    for r in recs:
        by.setdefault(r["meta"]["pair_id"], {})[r["gold"]["class"]] = r
    sessions, _ = masked.load_persona(root, "weekly", "p")
    for pair in by.values():
        m, c = pair["masked"], pair["control"]
        rg_m = (dt.date.fromisoformat(m["gold"]["replace_date"]) - dt.date.fromisoformat(m["input"]["add_date"])).days
        hc = dt.date.fromisoformat(c["input"]["add_date"]) + dt.timedelta(days=rg_m)
        assert dt.date.fromisoformat(c["meta"]["hide_date"]) == hc  # same elapsed time hidden
        for r in (m, c):
            h = dt.date.fromisoformat(r["meta"]["hide_date"])
            expect = {s["session_id"] for s in sessions if dt.date.fromisoformat(s["date"]) < h} | {r["input"]["add_session"]}
            assert set(masked.visible_session_ids(sessions, r["input"])) == expect


def test_matching_within_fifty_percent(root):
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    by = {}
    for r in recs:
        by.setdefault(r["meta"]["pair_id"], {})[r["gold"]["class"]] = r
    assert by
    for pair in by.values():
        gm, gc = pair["masked"]["meta"]["gap_days"], pair["control"]["meta"]["gap_days"]
        assert 0.5 * gm <= gc <= 1.5 * gm
    cids = [p["control"]["id"] for p in by.values()]
    assert len(cids) == len(set(cids))


def test_no_gold_or_evidence_reaches_method_input(root):
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    for r in recs:
        inp = masked.method_input(r)
        assert set(inp) <= set(masked.INPUT_FIELDS)
        blob = json.dumps(inp)
        for bad in ("gold", "holds", "replace_date", "replace_session", "forgetting_evidence", "memory_evidence",
                    "evaluation", SENTINEL, "has_answer"):
            assert bad not in blob
        assert SENTINEL not in json.dumps(r)


def test_predictions_do_not_depend_on_gold(root):
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    sessions, _ = masked.load_persona(root, "weekly", "p")
    ctx = masked_eval.Ctx({("weekly", "p"): sessions})
    flipped = json.loads(json.dumps(recs))
    for r in flipped:
        r["gold"] = {"holds": 1 - r["gold"]["holds"], "class": "garbage", "operation": "x", "replace_date": "1999-01-01",
                     "replace_session": -1}
    for pred in (masked_eval.Never(), masked_eval.Always(), masked_eval.Fixed(3.0), masked_eval.NewestFirst(2)):
        assert masked_eval.predict_all(pred, recs, ctx) == masked_eval.predict_all(pred, flipped, ctx)


def test_oracle_scores_100_and_never_is_50(root):
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    sessions, _ = masked.load_persona(root, "weekly", "p")
    ctx = masked_eval.Ctx({("weekly", "p"): sessions})
    pairs = masked_eval.group_pairs(recs)
    o = masked_eval.pair_scores(pairs, masked_eval.predict_all(masked_eval.Oracle(), recs, ctx))
    assert masked_eval.ba(o) == 100.0
    n = masked_eval.pair_scores(pairs, masked_eval.predict_all(masked_eval.Never(), recs, ctx))
    a = masked_eval.pair_scores(pairs, masked_eval.predict_all(masked_eval.Always(), recs, ctx))
    assert masked_eval.ba(n) == masked_eval.ba(a) == 50.0


def test_head_word_matches_builder(root):
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    for r in recs:
        assert masked.head_word(masked.method_input(r)) == r["meta"]["head"]


def test_lme_dates_and_split():
    t = masked.parse_lme_date("2023/05/20 (Sat) 02:21")
    assert t == dt.datetime(2023, 5, 20, 2, 21)
    dev, test = masked.split_ids(["b", "a", "c", "d", "e"])
    assert len(dev) == 3 and sorted(dev + test) == ["a", "b", "c", "d", "e"]


def test_built_files_if_present():
    for per in ("weekly", "monthly", "quarterly", "lme"):
        path = os.path.join(ROOT, "data", "masked", f"{per}.jsonl")
        if not os.path.exists(path):
            pytest.skip("data/masked not built")
        recs = [json.loads(l) for l in open(path)]
        pairs = masked_eval.group_pairs(recs)
        assert len(pairs) * 2 == len(recs)
        for m, c in pairs:
            for r in (m, c):
                assert dt.datetime.fromisoformat(r["input"]["q_date"]) > dt.datetime.fromisoformat(r["meta"]["hide_date"])
                assert "holds" not in json.dumps(masked.method_input(r))
            assert 0.5 * m["meta"]["gap_days"] - 1e-9 <= c["meta"]["gap_days"] <= 1.5 * m["meta"]["gap_days"] + 1e-9
            assert m["split"] == c["split"]


def test_real_weekly_hidden_sessions_absent():
    mroot = os.path.expanduser("~/work-data/11768/memora/data")
    path = os.path.join(ROOT, "data", "masked", "weekly.jsonl")
    if not (os.path.isdir(mroot) and os.path.exists(path)):
        pytest.skip("data not present")
    recs = [json.loads(l) for l in open(path)]
    cache = {}
    for r in recs:
        key = (r["set"], r["persona"])
        if key not in cache:
            cache[key] = masked.load_persona(mroot, *key)[0]
        sess = cache[key]
        vis = set(masked.visible_session_ids(sess, r["input"]))
        h = r["meta"]["hide_date"]
        late = {s["session_id"] for s in sess if s["date"] >= h and s["session_id"] != r["input"]["add_session"]}
        assert not (vis & late)
        if r["gold"]["class"] == "masked":
            assert r["gold"]["replace_session"] not in vis


def test_model_prompts_use_inputs_only_and_parse(root):
    from vh import masked_models as MM
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    for r in recs:
        inp = masked.method_input(r)
        for p in (MM.readout_prompt(inp), MM.readtime_prompt(inp), MM.kind_prompt(inp)):
            assert inp["statement"].split(" ")[2] in p or "[" in p
            for bad in (r["gold"]["replace_date"] or "~~", "MASKED-", SENTINEL, "gold", "holds"):
                assert bad not in p
        assert MM.readout_sentence(inp).count("[") == 1
        assert r["split"] == "dev"
    assert MM.parse_yesno("No.") is False and MM.parse_yesno("Yes") is True and MM.parse_yesno("maybe") is None
    assert MM.parse_kind("todo") == "todo_list" and MM.parse_kind("Expense.") == "food_expenses" and MM.parse_kind("x") is None


def test_prompt_files_are_dev_only():
    path = os.path.join(ROOT, "data", "masked", "prompts_dev_kind.jsonl")
    if not os.path.exists(path):
        pytest.skip("prompts not built")
    test_personas = {"startup_founder", "sales_manager", "financial_analyst", "marketing_manager", "business_executive"}
    for tag in ("readout", "readtime", "kind", "probe"):
        for l in open(os.path.join(ROOT, "data", "masked", f"prompts_dev_{tag}.jsonl")):
            assert not any(p in l for p in test_personas)


def test_model_row_plumbing_scores_100_when_replies_are_informative(root):
    """If a readout (or a yes/no reader) carried the gold signal, the pipeline must score it 100: no scoring fault."""
    from vh import buckets
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    sessions, _ = masked.load_persona(root, "weekly", "p")
    ctx = masked_eval.Ctx({("weekly", "p"): sessions})
    pairs = masked_eval.group_pairs(recs)
    bk = {r["id"]: (buckets.INDEX["minutes"] if r["gold"]["class"] == "masked" else buckets.INDEX["forever"]) for r in recs}
    f = masked_eval.ModelBucket("t", bk, 3).fit(pairs, ctx)
    assert masked_eval.ba(masked_eval.pair_scores(pairs, masked_eval.predict_all(f, recs, ctx))) == 100.0
    yes = {r["id"]: bool(r["gold"]["holds"]) for r in recs}
    assert masked_eval.ba(masked_eval.pair_scores(pairs, masked_eval.predict_all(masked_eval.ReadTime(yes), recs, ctx))) == 100.0
    # an uninformative readout (every statement 'instant') tunes to never-expire: 50, not below chance
    flat = {r["id"]: buckets.INDEX["instant"] for r in recs}
    g = masked_eval.ModelBucket("t", flat, 3).fit(pairs, ctx)
    assert masked_eval.ba(masked_eval.pair_scores(pairs, masked_eval.predict_all(g, recs, ctx))) == 50.0


# ----------------------------------------------------------------------------- gated test mode (stubbed; the real test split is never scored here)

def _score_mod():
    import importlib.util
    spec = importlib.util.spec_from_file_location("score_masked", os.path.join(ROOT, "scripts", "score_masked.py"))
    m = importlib.util.module_from_spec(spec)
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def frozen(tmp_path):
    from vh import masked_freeze
    d = tmp_path / "data" / "masked"
    d.mkdir(parents=True)
    (d / "counts.json").write_text(json.dumps({"split": {"dev": ["a"], "test": ["b"]}}))
    (d / "weekly.jsonl").write_text("{}\n")
    (tmp_path / "docs" / "freeze").mkdir(parents=True)
    return str(tmp_path), masked_freeze


class _Args:
    n_boot = 10
    memora_root = ""


def test_final_refuses_without_manifest(frozen):
    root, _ = frozen
    sm = _score_mod()
    calls = []
    with pytest.raises(SystemExit) as e:
        sm.run_final(_Args(), root=root, scorer=lambda a, r: calls.append(1))
    assert "manifest" in str(e.value) and not calls
    assert not os.path.exists(os.path.join(root, "results", "masked", "test_touch.log"))


def test_final_refuses_on_hash_mismatch(frozen):
    root, fz = frozen
    sm = _score_mod()
    fz.write_manifest(root, os.path.join(root, "docs", "freeze", "manifest.txt"))
    (open(os.path.join(root, "data", "masked", "weekly.jsonl"), "a")).write("{\"x\": 1}\n")
    calls = []
    with pytest.raises(SystemExit) as e:
        sm.run_final(_Args(), root=root, scorer=lambda a, r: calls.append(1))
    assert "changed since the freeze" in str(e.value) and not calls
    assert not os.path.exists(os.path.join(root, "results", "masked", "test_touch.log"))


def test_final_refuses_when_header_differs(frozen):
    root, fz = frozen
    sm = _score_mod()
    mp = os.path.join(root, "docs", "freeze", "manifest.txt")
    fz.write_manifest(root, mp)
    txt = open(mp).read().replace("# seed=1768", "# seed=1")
    open(mp, "w").write(txt)
    with pytest.raises(SystemExit):
        sm.run_final(_Args(), root=root, scorer=lambda a, r: None)


def test_final_writes_one_log_line_and_refuses_a_second_run(frozen):
    root, fz = frozen
    sm = _score_mod()
    fz.write_manifest(root, os.path.join(root, "docs", "freeze", "manifest.txt"))
    calls = []
    sm.run_final(_Args(), root=root, scorer=lambda a, r: calls.append(1))
    log = os.path.join(root, "results", "masked", "test_touch.log")
    assert len(open(log).read().strip().splitlines()) == 1 and calls == [1]
    with pytest.raises(SystemExit) as e:
        sm.run_final(_Args(), root=root, scorer=lambda a, r: calls.append(2))
    assert "already scored" in str(e.value) and calls == [1]
    assert len(open(log).read().strip().splitlines()) == 1


def test_final_log_is_written_even_if_scoring_crashes(frozen):
    root, fz = frozen
    sm = _score_mod()
    fz.write_manifest(root, os.path.join(root, "docs", "freeze", "manifest.txt"))

    def boom(a, r):
        raise RuntimeError("x")
    with pytest.raises(RuntimeError):
        sm.run_final(_Args(), root=root, scorer=boom)
    assert os.path.exists(os.path.join(root, "results", "masked", "test_touch.log"))


def test_fit_uses_dev_pairs_only(root):
    sm = _score_mod()
    recs, _ = masked.build_persona(root, "weekly", "p", "dev")
    sessions, _ = masked.load_persona(root, "weekly", "p")
    ctx = masked_eval.Ctx({("weekly", "p"): sessions})
    pairs = masked_eval.group_pairs(recs)
    fitted = sm.fit_on_dev({"f": masked_eval.Fixed(), "k": masked_eval.ByKey("kind")}, pairs, ctx)
    assert set(fitted) == {"f", "k"}
    leaked = json.loads(json.dumps(recs))
    for r in leaked:
        r["split"] = "test"
    with pytest.raises(AssertionError):
        sm.fit_on_dev({"f": masked_eval.Fixed()}, masked_eval.group_pairs(leaked), ctx)


def test_cli_test_split_needs_final_flag(monkeypatch):
    sm = _score_mod()
    monkeypatch.setattr(sys, "argv", ["score_masked.py", "--split", "test"])
    with pytest.raises(SystemExit) as e:
        sm.main()
    assert "--final" in str(e.value)


def test_stays_prompt_is_the_uds_wording():
    from vh import masked_models as MM
    src = open(os.path.join(ROOT, "scripts", "make_prompts_v2.py")).read()
    for piece in ("Suppose this sentence is stored as a fact about the world. Counting from when it was ",
                  "written, how long does what the bracketed word describes stay true? ",
                  "Read the sentence and focus on the word in [brackets].\\n\\n"):
        assert piece in src
    assert "Suppose this sentence is stored as a fact about the world. Counting from when it was written, how long does what the bracketed word describes stay true?" in MM.CONTENT
    assert MM.CONTENT.startswith("Read the sentence and focus on the word in [brackets].")
