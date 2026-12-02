"""Checks for the harness exporter: schema in our code, hidden session absent, and (if the clone exists)
the harness's own loader parses the files. The clone is only read: it is imported in a subprocess with
-I -B (no bytecode, no user site) and its file times are compared before and after."""
import json, os, subprocess, sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import export_harness as eh, masked, stream  # noqa: E402

CLONE = os.path.expanduser("~/work-data/11768/teammate-repo")


def fake_memora(tmp_path):
    """One persona: preference A added day 1 and deleted day 10; preference B added day 2, never replaced."""
    base = tmp_path / "weekly" / "p1"
    (base / "conversations").mkdir(parents=True)

    def sess(i, date, typ, op, od):
        return {"session_id": i, "session_type": typ, "operation": op, "operation_details": od, "date": date,
                "persona": "p1", "conversation": [{"turn": 1, "speaker": "user_agent", "message": f"hello {i}"},
                                                    {"turn": 2, "speaker": "ai_agent", "message": "hi"}]}
    rows = [sess(1, "2025-01-01", "preference", "add", {"preference": "like", "subcategory": "music", "item": "jazz"}),
            sess(2, "2025-01-02", "preference", "add", {"preference": "like", "subcategory": "food", "item": "tea"}),
            sess(3, "2025-01-05", "no_memory", None, {}),
            sess(4, "2025-01-10", "preference", "delete", {"preference": "like", "subcategory": "music", "item": "jazz"}),
            sess(5, "2025-01-15", "no_memory", None, {}),
            sess(6, "2025-02-10", "no_memory", None, {})]
    for s in rows:
        json.dump(s, open(base / "conversations" / f"session_{s['session_id']:04d}.json", "w"))
    json.dump({"questions": {"x": [{"question_date": "2025-02-10"}]}}, open(base / "evaluation_questions_p1.json", "w"))
    return str(tmp_path)


def test_memora_hidden_session_removed(tmp_path):
    root = fake_memora(tmp_path)
    recs, _ = masked.build_persona(root, "weekly", "p1", "dev")
    assert {r["gold"]["class"] for r in recs} == {"masked", "control"}
    hs = eh.memora_histories(root, "weekly", "dev", recs)
    assert hs and all(eh.validate_history(h) == [] for h in hs)
    for h in hs:
        ids = {s["id"] for s in h["sessions"]}
        for q in h["questions"]:
            r = next(r for r in recs if r["id"] == q["id"])
            hide = r["meta"]["hide_date"]
            assert all(s["observed_at"] < hide or s["id"] == q["evidence_ids"][0] for s in h["sessions"])
            if r["gold"]["class"] == "masked":
                assert f"{r['gold']['replace_session']:04d}" not in ids
                assert q["answers"] == ["no"]
            else:
                assert q["answers"] == ["yes"]
            assert q["date"] == "2025-02-10" and "still true" in q["text"]


def test_uds_schema_and_gold():
    items = [{"id": f"x{i}", "sentence": f"He ran number {i}", "predicate": "ran", "labels": [i % 11, 3, 7]} for i in range(40)]
    cfg = stream.StreamConfig(seed=3, p_announce=1.0, p_remention=0.5, n_probes=3)
    hs = eh.uds_histories(items, cfg)
    assert len(hs) == 40 and all(eh.validate_history(h) == [] for h in hs)
    for h in hs:
        end = [s for s in h["sessions"] if s["id"] == "end"]
        for q in h["questions"]:
            if end:  # announced end: question after it is answered no, before it yes
                assert (q["date"] >= end[0]["observed_at"]) == (q["answers"] == ["no"])
            assert "yes or no" in q["text"]
    qids = [q["id"] for h in hs for q in h["questions"]]
    assert len(qids) == len(set(qids)) == 120


def test_validator_catches_bad_rows():
    h = eh.history_row("h", "b", "s", [{"id": "a", "text": "t", "observed_at": "2025-01-01"}],
                       [eh.question_row("q", "t?", True, "c", "2025-01-02", ["zzz"])])
    assert any("evidence" in p for p in eh.validate_history(h))
    h["sessions"] = []
    assert eh.validate_history(h)


LOADER = """
import sys, json
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
from memory_canvas.data import load_histories
hs = load_histories(sys.argv[2])
print(json.dumps({"histories": len(hs), "questions": sum(len(h.questions) for h in hs)}))
"""


def snapshot(root):
    return sorted((os.path.join(d, f), os.stat(os.path.join(d, f)).st_mtime_ns)
                  for d, _, fs in os.walk(root) for f in fs)


@pytest.mark.skipif(not os.path.isdir(os.path.join(CLONE, "memory_canvas")), reason="harness clone absent")
def test_harness_loader_parses_our_files(tmp_path):
    root = fake_memora(tmp_path)
    recs, _ = masked.build_persona(root, "weekly", "p1", "dev")
    items = [{"id": f"x{i}", "sentence": f"She owns item {i}", "predicate": "owns", "labels": [5, 6, 7]} for i in range(5)]
    paths = {"memora": (tmp_path / "m.jsonl", eh.memora_histories(root, "weekly", "dev", recs)),
             "uds": (tmp_path / "u.jsonl", eh.uds_histories(items, stream.StreamConfig(seed=1, p_announce=0.5)))}
    before = snapshot(CLONE)
    for name, (path, hs) in paths.items():
        eh.write_set(str(path), hs, {"set": name, "split": "dev"})
        out = subprocess.run([sys.executable, "-I", "-B", "-c", LOADER, CLONE, str(path)],
                             capture_output=True, text=True, env={"PYTHONDONTWRITEBYTECODE": "1"})
        assert out.returncode == 0, out.stderr
        got = json.loads(out.stdout)
        assert got == {"histories": len(hs), "questions": sum(len(h["questions"]) for h in hs)}
    assert snapshot(CLONE) == before
