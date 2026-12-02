"""Dev-only analysis: balanced accuracy at one fixed probe gap, per policy. Never touches the test split.

At a single gap every constant lifetime answers the same for all facts, so one tuned lifetime scores 50.
That isolates whether per-statement prediction adds anything. Two readings per gap:
  shift tuned at the main window (1 minute to 10 years), applied unchanged, and
  shift tuned on dev at this gap (optimistic: tuned and scored on the same dev facts).
Policies: never, one tuned lifetime, per-word prior, kind prior, human reference, zero-shot readouts with
the act wording, and a two-class baseline (statements with a dynamic reading against the rest,
two lifetimes tuned on dev) built from existing labels, not from new annotation.
Usage: .venv/bin/python scripts/fixed_gap.py   -> results/dev_explore/fixed_gap.md
"""
import json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_eval as R
from vh import buckets, predictors, score

ROOT = R.ROOT
GAPS = {"1 hour": buckets.HOUR, "1 day": buckets.DAY, "1 week": 7 * buckets.DAY,
        "1 month": 30 * buckets.DAY, "1 year": buckets.YEAR, "5 years": 5 * buckets.YEAR}
N_BOOT = 1000

items = [json.loads(l) for l in open(os.path.join(ROOT, "data/processed/items.jsonl"))]
train = [it for it in items if it["split"] == "train"]
dev = [it for it in items if it["split"] == "dev" and len(it["labels"]) >= 2]
_, glob = predictors.lexical_table(train)
P = os.path.join(ROOT, "data/predictions")
FILES = {"qwen3_8b": "qwen3_8b_v2_dev.jsonl", "qwen3_32b": "qwen3_32b_v2_dev_modal.jsonl",
         "sail_dsv4flash": "sail_dsv4flash_v2_dev.jsonl"}
llm_dev = {}
for name, f in FILES.items():
    rows = {}
    for l in open(os.path.join(P, f)):
        r = json.loads(l)
        if r["id"].startswith("v2act::"):
            r["id"] = r["id"][7:]; rows[r["id"]] = r
    from vh import readout
    out = {}
    for it in dev:
        b = readout.bucket(rows[it["id"]]) if it["id"] in rows else None
        out[it["id"]] = glob if b is None else b
    llm_dev[name] = out

def cfg_at(gap):
    c = dict(R.PRIMARY); c.update(delay_min=gap, delay_max=gap); return c

def ba_from_counts(c):
    return score.metrics(c)["balanced_accuracy"]

def boot_ci(c, rng):
    n = len(c); vals = []
    for _ in range(N_BOOT):
        idx = rng.integers(0, n, n); vals.append(ba_from_counts(c[idx]))
    return np.percentile(vals, [2.5, 97.5])

def ttl_for(name, its, facts, tau, shift):
    if name in llm_dev:
        return predictors.ttls("llm", its, facts, llm=llm_dev[name], shift=shift)
    return predictors.ttls(name, its, facts, train_items=train, tau=tau, shift=shift)

main_tau, main_shift = R.tune(R.PRIMARY, dev, train, llm_dev)
POL = ["never", "fixed", "lexical", "type", "human_other"] + list(llm_dev)
dyn = np.array([bool(it.get("dynamic")) for it in dev])
rng = np.random.default_rng(0)
rows_out = {}
for gname, g in GAPS.items():
    cfg = cfg_at(g)
    facts, its, pr = R.make_facts(dev, cfg)
    n = len(dev)
    gap_tau, gap_shift = R.tune(cfg, dev, train, llm_dev)
    cell = {}
    for name in POL:
        for mode, tau, sh in (("main", main_tau, main_shift), ("gap", gap_tau, gap_shift)):
            s = 0.0 if name in ("never", "fixed") else sh.get(name, 0.0)
            t = ttl_for(name, its, facts, tau, s)
            c = R.cluster_counts(facts, t, n, pr)
            lo, hi = boot_ci(c, rng)
            cell[(name, mode)] = (ba_from_counts(c) * 100, lo * 100, hi * 100)
    # two-class baseline: statements with a dynamic reading vs the rest; two lifetimes tuned on dev at this gap
    best = None
    grid = [math.exp(x) for x in np.linspace(math.log(60), math.log(100 * buckets.YEAR), 41)]
    nseed = len(R.SEEDS)
    dyn_all = np.tile(dyn, nseed)
    for a in grid:
        for b in grid:
            t = np.where(dyn_all, a, b)
            v = R.bacc(facts, t, n, pr)
            if best is None or v > best[0]: best = (v, a, b)
    t = np.where(dyn_all, best[1], best[2]); c = R.cluster_counts(facts, t, n, pr)
    lo, hi = boot_ci(c, rng)
    cell[("two_class", "gap")] = (ba_from_counts(c) * 100, lo * 100, hi * 100)
    rows_out[gname] = cell

lines = ["# Fixed-gap analysis (dev only, never the test split)", "",
 "Balanced accuracy % [95% interval over statements] at one probe gap. At a single gap a constant lifetime answers the same for every fact, so 'fixed' (one tuned lifetime) and 'never' score near 50. "
 "'main' = shifts tuned at the main window (1 minute to 10 years) and applied unchanged; 'gap' = shifts tuned on dev at this gap (optimistic: tuned and scored on the same dev facts). "
 "'two_class' = statements with a dynamic reading against the rest, two lifetimes tuned at this gap (existing labels; it is the nearest proxy for passing state against lasting trait, not the same concept). Silent endings, 30% re-mentioned, act wording for the readouts.", ""]
for mode in ("main", "gap"):
    lines += [f"## Shift tuned: {mode}", "", "| Policy | " + " | ".join(GAPS) + " |", "|---|" + "---|" * len(GAPS)]
    for name in POL + (["two_class"] if mode == "gap" else []):
        row = []
        for gname in GAPS:
            v = rows_out[gname].get((name, mode))
            row.append("n/a" if v is None else f"{v[0]:.1f} [{v[1]:.1f}, {v[2]:.1f}]")
        lines.append(f"| {name} | " + " | ".join(row) + " |")
    lines.append("")
open(os.path.join(ROOT, "results/dev_explore/fixed_gap.md"), "w").write("\n".join(lines))
print("\n".join(lines))
