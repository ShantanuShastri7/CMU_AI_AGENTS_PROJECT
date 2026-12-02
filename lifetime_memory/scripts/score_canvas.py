"""Score the harness runs (C0-C3 and source-text baselines) on the Memora masked dev pairs.

Usage: .venv/bin/python -I -B scripts/score_canvas.py [--runs results/canvas_dev] [--out results/canvas_dev]
Reads <runs>/run_*/results.jsonl written by scripts/canvas_cli.py and data/masked/*.jsonl (dev only).
A reply counts as yes or no by its first word (scorer is ours; the harness's own lexical score is reported
beside it). A pair scores (masked answered no + control answered yes) / 2; balanced accuracy is the mean,
with a persona-cluster 95% interval (5 clusters). Rows that errored or gave no yes/no count as wrong and are
reported. Tokens per question = reader input + output tokens per answered question (extraction is a fixture, 0).
Writes <out>/dev_canvas.{md,json} and <out>/worst_cases.jsonl (seeded 50 of the wrong masked answers, C2).
"""
import argparse, collections, glob, json, os, random, re, sys

import numpy as np

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import masked_eval as me  # noqa: E402

ORDER = ["no_memory", "recent", "raw_rag", "C0", "C1", "C2", "C3", "life_kind_model", "life_word_prior", "life_oracle"]
LABEL = {"no_memory": "no memory (question and date only)", "recent": "recent source text (2,048-token cap)",
         "raw_rag": "source-text retrieval (BM25 chunks, 2,048-token cap)", "C0": "C0 append-only facts",
         "C1": "C1 current snapshot", "C2": "C2 archive of versions", "C3": "C3 version chains with status",
         "life_kind_model": "C3 + end date from per-kind lifetime (kind read by a model)",
         "life_word_prior": "C3 + end date from the word prior",
         "life_oracle": "C3 + end date from the real replacement date (ceiling)"}


def first_word(text):
    w = re.findall(r"[a-z]+", (text or "").lower())
    return w[0] if w and w[0] in ("yes", "no") else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=os.path.join(ROOT, "results", "canvas_dev"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "canvas_dev"))
    ap.add_argument("--n-boot", type=int, default=2000)
    a = ap.parse_args()
    recs = []
    for per in ("weekly", "monthly", "quarterly"):
        for l in open(os.path.join(ROOT, "data", "masked", f"{per}.jsonl")):
            r = json.loads(l)
            if r["split"] == "dev":
                recs.append(r)
    pairs = me.group_pairs(recs)
    rows = collections.defaultdict(dict)  # cond -> qid -> row (last wins)
    for f in sorted(glob.glob(os.path.join(a.runs, "run_*", "results.jsonl"))):
        for l in open(f):
            x = json.loads(l)
            run = os.path.basename(os.path.dirname(f))
            key = "life_" + re.sub(r"_(weekly|monthly|q\d)$", "", run[len("run_life_"):]) if run.startswith("run_life_") else x["condition"]
            rows[key][x["question_id"]] = x
    res, table = {}, []
    for c in [c for c in ORDER if c in rows]:
        got = rows[c]
        holds = {}
        n_bad = 0
        for r in recs:
            x = got.get(r["id"])
            w = first_word(x.get("prediction")) if x and x["status"] == "ok" else None
            if w is None:
                n_bad += 1
            # a missing or unparsed reply is wrong for both classes
            gold = bool(r["gold"]["holds"])
            holds[r["id"]] = (w == "yes") if w is not None else (not gold)
        sc = me.pair_scores(pairs, holds)
        ci, _ = me.boot([sc], pairs, n=a.n_boot)
        m_ok = np.mean([not holds[m["id"]] for m, _ in pairs]) * 100
        c_ok = np.mean([holds[k["id"]] for _, k in pairs]) * 100
        tok = [x["reader_usage"]["input_tokens"] + x["reader_usage"]["output_tokens"] for x in got.values() if x["status"] == "ok"]
        lex = np.mean([x["score"] for x in got.values() if x["status"] == "ok" and x["score"] is not None]) * 100
        res[c] = {"ba": me.ba(sc), "ci": ci[0], "masked_correct": m_ok, "control_correct": c_ok,
                  "tokens_per_question": float(np.mean(tok)) if tok else None, "answered": len(tok),
                  "unanswered_or_unparsed": n_bad, "harness_lexical_accuracy": float(lex), "holds": holds,
                  "scores": sc.tolist()}
    # difference of each canvas condition to no_memory and to C0 (persona-cluster)
    diffs = {}
    for c in res:
        for ref in ("no_memory", "C0") + (("C3",) if c.startswith("life_") else ()):
            if c != ref and ref in res:
                _, d = me.boot([np.array(res[ref]["scores"]), np.array(res[c]["scores"])], pairs, n=a.n_boot)
                diffs[f"{c}-{ref}"] = [float(np.mean(res[c]["scores"]) - np.mean(res[ref]["scores"])) * 100, d[0]]
    out = {c: {k: v for k, v in r.items() if k not in ("holds", "scores")} for c, r in res.items()}
    json.dump({"pairs": len(pairs), "rows": out, "diffs": diffs}, open(os.path.join(a.out, "dev_canvas.json"), "w"), indent=1)
    lines = ["# Canvas conditions and source-text baselines, Memora masked dev (provisional reader: DeepSeek V4 Flash)", "",
             f"Dev pairs: {len(pairs)} (one masked and one matched control each). Balanced accuracy %, persona-cluster 95% interval (5 clusters).", "",
             "| condition | balanced accuracy | masked answered no | control answered yes | tokens per question | unanswered |", "|---|---|---|---|---|---|"]
    for c, r in out.items():
        lines.append(f"| {LABEL[c]} | {r['ba']:.1f} [{r['ci'][0]:.1f}, {r['ci'][1]:.1f}] | {r['masked_correct']:.1f} | {r['control_correct']:.1f} | "
                     f"{r['tokens_per_question']:.0f} | {r['unanswered_or_unparsed']} |")
    lines += ["", "## Differences (points)", ""]
    for k, (d, ci) in diffs.items():
        lines.append(f"- {k}: {d:+.1f} [{ci[0]:+.1f}, {ci[1]:+.1f}]")
    open(os.path.join(a.out, "dev_canvas.md"), "w").write("\n".join(lines) + "\n")
    if "C2" in res:
        wrong = [m for m, _ in pairs if res["C2"]["holds"][m["id"]]]
        random.Random(1768).shuffle(wrong)
        with open(os.path.join(a.out, "worst_cases.jsonl"), "w") as f:
            for m in wrong[:50]:
                x = rows["C2"].get(m["id"], {})
                f.write(json.dumps({"id": m["id"], "statement": m["input"]["statement"], "kind": m["meta"].get("kind"),
                                    "reply": x.get("prediction"), "plan": x.get("plan", {}).get("mode"),
                                    "memory_tokens": (x.get("memory") or [{}])[0].get("memory_tokens")}, ensure_ascii=False) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
