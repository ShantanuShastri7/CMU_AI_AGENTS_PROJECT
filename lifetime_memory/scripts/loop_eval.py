"""Improvement-loop eval: dev only, deterministic, prints SCORE and GUARD.

SCORE: balanced accuracy (0-1) of the LLM lifetime policy on dev, silent endings,
       with its one-number shift tuned on dev (same as run_eval.py).
GUARD: mean bucket distance (MAE) to a held-out annotator on dev; must not rise
       more than 0.05 above the baseline's.
Usage: python scripts/loop_eval.py data/predictions/qwen3_32b_v1.jsonl
"""
import json, math, os, sys
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from vh import agreement, predictors, readout  # noqa: E402
import run_eval as R  # noqa: E402

path = os.path.join(ROOT, sys.argv[1])
items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
train = [it for it in items if it["split"] == "train"]
dev = [it for it in items if it["split"] == "dev" and len(it["labels"]) >= 2]
_, glob = predictors.lexical_table(train)
rep = {json.loads(l)["id"]: json.loads(l) for l in open(path)}
llm, fails = {}, 0
for it in dev:
    b = readout.bucket(rep[it["id"]]) if it["id"] in rep else None
    if b is None:
        fails += 1; b = glob
    llm[it["id"]] = b
facts, its, pr = R.make_facts(dev, R.PRIMARY)
base = np.array(predictors.ttls("llm", its, facts, llm=llm))
best = max(R.SHIFT_GRID, key=lambda s: R.bacc(facts, base * math.exp(s), len(dev), pr))
score = R.bacc(facts, base * math.exp(best), len(dev), pr)
guard = agreement.evaluate(dev, [llm[it["id"]] for it in dev], n_boot=1)["mae"][0]
print(f"parse_failures: {fails}  shift: {best:+.2f}")
print(f"GUARD: {guard:.4f}")
print(f"SCORE: {score:.4f}")
