"""List, per fact, how each step-1 predictor judged the two arms (reads results/transfer/readouts.json and step1.json; no model call).
Usage: .venv/bin/python -I -B scripts/transfer_cases1.py   Writes results/transfer/step1_cases.md for the hand reading of errors."""
import json, math, os, sys
sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts"))
import transfer_step1 as T1  # noqa: E402

D = os.path.join(ROOT, "results", "transfer")
facts = T1.load_facts()
rep = json.load(open(os.path.join(D, "readouts.json")))
table, glob_b, shift, taus = T1.memora_fits()
lf = T1.lifetimes(facts, rep, table, glob_b, shift, taus)
thr = json.load(open(os.path.join(D, "step1.json")))["threshold_days"]
rows = ["| split | probe | statement | age hidden / still_true (days) | kind | verb | threshold lifetime | word prior (d) | per-kind (d) | zero-shot bucket | errors (hidden=ended, still_true=holds) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
def err(f, tau):
    e = []
    if not f["age_h"] > tau: e.append("hidden missed")
    if not f["age_s"] <= tau: e.append("still_true called ended")
    return ", ".join(e) or "ok"
for f in facts:
    l = lf[f["id"]]
    fmt = lambda t: "inf" if math.isinf(t) else f"{t:.1f}"
    rows.append(f"| {f['split']} | {f['id']} | {f['statement'][:90]} | {f['age_h']:.1f} / {f['age_s']:.1f} | {l['kind']} | {l['verb']} | thr {err(f, thr)}; wp {err(f, l['word_prior'])}; kind {err(f, l['per_kind'])} | {fmt(l['word_prior'])} | {fmt(l['per_kind'])} | {l['dur_bucket']} | zero-shot {err(f, l['zero_shot'])} |")
open(os.path.join(D, "step1_cases.md"), "w").write("\n".join(rows) + "\n")
print(len(facts), "facts")
