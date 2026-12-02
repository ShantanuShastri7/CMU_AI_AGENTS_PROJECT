"""Offline demo: do the harness's canvas conditions keep a memory when its update is hidden?

Usage: .venv/bin/python -I -B scripts/export_demo.py [--n-pairs 5] [--out results/export_demo]
Takes the first N masked/control pairs (sorted by id) of data/masked/weekly.jsonl, dev split, builds fixture
histories (see vh.export_harness.structured_sessions) twice, once with the hidden session removed and once
with the full history up to the question date, loads both through the harness's own loader, builds its
FactCanvas and retrieves for each probe under C0 to C3. No model call, no network, nothing written in the
harness clone. Writes <out>/demo_{hidden,full}.jsonl and <out>/demo_results.{json,md}.
"""
import argparse, json, os, sys

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import export_harness as eh, masked  # noqa: E402

CLONE = os.path.expanduser("~/work-data/11768/teammate-repo")
MEMORA = os.path.expanduser("~/work-data/11768/memora/data")
CONDS = ["C0", "C1", "C2", "C3"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-pairs", type=int, default=5)
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "export_demo"))
    a = ap.parse_args()
    sys.path.insert(0, CLONE)
    from memory_canvas.data import load_histories
    from memory_canvas.extract import extract, plan
    from memory_canvas.memory import FactCanvas
    from memory_canvas.tokens import TokenCounter
    os.makedirs(a.out, exist_ok=True)

    recs = [json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", "weekly.jsonl"))]
    dev = {r["id"]: r for r in recs if r["split"] == "dev"}
    masked_ids = sorted(i for i, r in dev.items() if r["gold"]["class"] == "masked")[:a.n_pairs]
    chosen = []
    for i in masked_ids:
        chosen += [dev[i], dev[dev[i]["meta"]["partner"]]]
    cache, hist = {}, {"hidden": [], "full": []}
    for r in chosen:
        inp = r["input"]
        key = (r["set"], r["persona"])
        if key not in cache:
            cache[key] = masked.load_persona(MEMORA, r["set"], r["persona"])[0]
        sessions = cache[key]
        vis_hidden = masked.visible_session_ids(sessions, inp)
        vis_full = [s["session_id"] for s in sessions if s["date"] <= inp["q_date"]]
        for tag, vis in (("hidden", vis_hidden), ("full", vis_full)):
            sess = eh.structured_sessions(sessions, vis)
            q = eh.question_row(r["id"], eh.yes_no_question(inp["statement"]), r["gold"]["holds"],
                                r["gold"]["class"], inp["q_date"], [f"{inp['add_session']:04d}"])
            hist[tag].append(eh.history_row(f"demo-{tag}-{r['id'].replace('/', '_')}", "masked-memora-fixture",
                                            f"memora/{r['set']}/{r['persona']}", sess, [q]))
    for tag, hs in hist.items():
        with open(os.path.join(a.out, f"demo_{tag}.jsonl"), "w") as f:
            for h in hs:
                f.write(json.dumps(h, ensure_ascii=False) + "\n")

    counter = TokenCounter()
    config = {"experiment": {"extraction": "structured"}}
    rows = []
    for tag in ("hidden", "full"):
        loaded = load_histories(os.path.join(a.out, f"demo_{tag}.jsonl"))
        for h, r in zip(loaded, chosen):
            facts, _ = extract(h, config, None)
            store = FactCanvas(h, facts, counter, 2048, 8, 4000)
            q = h.questions[0]
            qp, _ = plan(q, config, None)
            target_attr = eh.structured_attribute(masked.render_add(
                next(s for s in cache[(r["set"], r["persona"])] if s["session_id"] == r["input"]["add_session"]))[0])
            for c in CONDS:
                v = store.retrieve(qp.terms or q.text, qp, c, q.date)
                tfacts = [f for f in facts if f.attribute == target_attr]
                kept = [f.id for f in tfacts if f.id in v.retained_ids]
                rows.append({"id": r["id"], "class": r["gold"]["class"], "history": tag, "condition": c,
                             "plan_mode": qp.mode, "stored_records": v.stored_records,
                             "retained": len(v.retained_ids), "memory_tokens": v.memory_tokens,
                             "target_facts": len(tfacts), "target_retained": len(kept),
                             "target_kept": bool(kept)})
    json.dump(rows, open(os.path.join(a.out, "demo_results.json"), "w"), indent=1)

    def agg(tag, c, cls):
        rs = [x for x in rows if x["history"] == tag and x["condition"] == c and x["class"] == cls]
        return len(rs), sum(x["target_kept"] for x in rs), sum(x["stored_records"] for x in rs) / len(rs), sum(x["retained"] for x in rs) / len(rs)

    L = ["# Offline fixture: does the target memory survive each canvas condition?", "",
         f"{len(chosen)} probes ({a.n_pairs} masked, {a.n_pairs} control), weekly dev. 'hidden' = update session removed (our export); 'full' = every session up to the question date. "
         "Fixture facts come from our own add/update/delete rules, not from a model. Retrieval is the harness's FactCanvas.retrieve, query = question text, 2048-token budget, top_k 8.", "",
         "| class | history | condition | target memory kept | mean stored records | mean retained in reader context |", "|---|---|---|---|---|---|"]
    for cls in ("masked", "control"):
        for tag in ("hidden", "full"):
            for c in CONDS:
                n, k, st, rt = agg(tag, c, cls)
                L.append(f"| {cls} | {tag} | {c} | {k}/{n} | {st:.1f} | {rt:.1f} |")
    modes = {}
    for x in rows:
        modes[x["plan_mode"]] = modes.get(x["plan_mode"], 0) + 1
    L += ["", "Planner modes across rows: " + json.dumps(modes)]
    open(os.path.join(a.out, "demo_results.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
