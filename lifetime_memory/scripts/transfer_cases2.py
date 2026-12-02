"""Step 2 follow-up from results/transfer/step2_perfact.json (no model call): stated-accuracy differences on test, and replies for the hand reading.
Usage: .venv/bin/python -I -B scripts/transfer_cases2.py   Writes results/transfer/step2_extra.md and step2_cases.md."""
import json, os, random, collections
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
D = os.path.join(ROOT, "results", "transfer")
d = json.load(open(os.path.join(D, "step2_perfact.json")))
test = [p for p, v in d["C3|none"].items() if v["split"] == "test"]
rng = random.Random(1768); idx = [[rng.randrange(len(test)) for _ in test] for _ in range(2000)]
def diff(a, b, m):
    A = np.array([d[a][p][m] for p in test], float); B = np.array([d[b][p][m] for p in test], float)
    x = [100 * (A[i].mean() - B[i].mean()) for i in idx]
    return f"{100*(A.mean()-B.mean()):+.1f} [{np.percentile(x,2.5):+.1f}, {np.percentile(x,97.5):+.1f}]"
L = ["# Step 2 extra, test (32 facts): differences to versioning only (C3), bootstrap over facts", "", "| condition | stated accuracy | stale (hidden) | false doubt (still_true) | pair score | hidden replies that are 'I don't know' |", "|---|---|---|---|---|---|"]
for k in d:
    if k == "C3|none": continue
    L.append(f"| {k} | {diff(k,'C3|none','stated')} | {diff(k,'C3|none','stale')} | {diff(k,'C3|none','false_doubt')} | {diff(k,'C3|none','pair')} | {sum(d[k][p]['idk_hidden'] for p in test)} of 32 |")
open(os.path.join(D, "step2_extra.md"), "w").write("\n".join(L) + "\n"); print("\n".join(L))
# cases for hand reading: C3 and the tuned hard form, all 44 facts
rows = []
for p in d["C3|none"]:
    for k in ("C3|none", "C3|tuned_hard", "C3|kind_hard"):
        x = d[k][p]
        rows.append(f"- {p} [{x['split']}] {k}: hidden `{x['preds']['hidden'][:90]}` | still_true `{x['preds']['still_true'][:90]}` | stated `{x['preds']['stated'][:70]}` | stale={x['stale']} falsedoubt={x['false_doubt']} stated_ok={x['stated']}")
open(os.path.join(D, "step2_cases.md"), "w").write("\n".join(rows) + "\n")
