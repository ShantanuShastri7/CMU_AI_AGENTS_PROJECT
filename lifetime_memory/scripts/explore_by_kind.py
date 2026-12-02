"""Exploratory (dev only): which kinds of facts gain most from a per-fact lifetime.

Uses the same stream, tuning and readout as run_eval.py (silent endings, 30% re-mention,
5 seeds, one number tuned on all of dev per policy). Breaks balanced accuracy down by
(a) state vs event, (b) specific vs general, (c) both together (groups come from the dataset's genericity labels;
not from the duration labels, which would condition on the answer). Intervals:
paired bootstrap over statements within the group (1000 resamples).
Usage: python scripts/explore_by_kind.py NAME=PREDICTIONS[::PREFIX] ... > results/dev_explore/by_kind.md
"""
import json, math, os, sys
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from vh import predictors, readout  # noqa: E402
import run_eval as R  # noqa: E402

items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
train = [it for it in items if it["split"] == "train"]
dev = [it for it in items if it["split"] == "dev" and len(it["labels"]) >= 2]
_, glob = predictors.lexical_table(train)
llms = {}
for arg in sys.argv[1:]:
    name, spec = arg.split("=", 1)
    path, _, prefix = spec.partition("::")
    rep = {}
    for l in open(os.path.join(ROOT, path)):
        r = json.loads(l)
        if prefix:
            if not r["id"].startswith(prefix + "::"):
                continue
            r["id"] = r["id"].split("::", 1)[1]
        rep[r["id"]] = r
    out = {}
    for it in dev:
        bk = readout.bucket(rep[it["id"]]) if it["id"] in rep else None
        out[it["id"]] = glob if bk is None else bk
    llms[name] = out

tau, shifts = R.tune(R.PRIMARY, dev, train, llms)
facts, its, pr = R.make_facts(dev, R.PRIMARY)
n = len(dev)
pol = {"fixed": R.cluster_counts(facts, [tau] * len(facts), n, pr)}
for name in ["lexical", "human_other"] + list(llms):
    base = np.array(R.base_ttls(name, its, facts, train, llms.get(name)))
    pol[name] = R.cluster_counts(facts, base * math.exp(shifts[name]), n, pr)

def ba(c):
    tp, fn, tn, fp = c.sum(0).astype(float)
    return 50 * (tp / (tp + fn) + tn / (tn + fp))

def med(it):
    return predictors.median_bucket(it["labels"])

groups = [
    ("All dev", lambda it: True),
    ("State (not an event)", lambda it: it.get("dynamic") == 0),
    ("Event", lambda it: it.get("dynamic") == 1),
    ("About something specific", lambda it: it.get("particular") == 1),
    ("General or habitual", lambda it: it.get("particular") == 0),
    ("Specific state that actually holds (construct subset)", lambda it: it.get("construct") is True),
    ("Specific event", lambda it: it.get("particular") == 1 and it.get("dynamic") == 1),
]
rng = np.random.default_rng(0)
names = [k for k in pol if k != "fixed"]
print("| Kind of fact | n | One lifetime (bal. acc. %) | " + " | ".join(f"{k} vs one lifetime" for k in names) + " |")
print("|---|---|---|" + "---|" * len(names))
for label, f in groups:
    idx = np.array([i for i, it in enumerate(dev) if f(it)])
    if len(idx) < 30:
        continue
    row = [label, str(len(idx)), f"{ba(pol['fixed'][idx]):.1f}"]
    boots = rng.integers(0, len(idx), size=(1000, len(idx)))
    for k in names:
        d = ba(pol[k][idx]) - ba(pol["fixed"][idx])
        bs = [ba(pol[k][idx[b]]) - ba(pol["fixed"][idx[b]]) for b in boots]
        lo, hi = np.percentile(bs, [2.5, 97.5])
        row.append(f"{d:+.1f} [{lo:+.1f}, {hi:+.1f}]")
    print("| " + " | ".join(row) + " |")
print(f"\nTuned on all dev: one lifetime {tau:.0f} s; shifts " + ", ".join(f"{k} {v:+.2f}" for k, v in shifts.items()))
