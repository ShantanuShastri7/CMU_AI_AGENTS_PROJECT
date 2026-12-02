"""Exploratory (dev only) baseline: use a duration written in the sentence, else one lifetime.

Rule, fixed before scoring: "for <number> <unit>", "<number> <unit> long|old", "all day|night|
week|month|year", "forever|permanently". Matched anywhere in the sentence (not tied to the
predicate). Facts with no match get the one lifetime, tuned on dev for this policy.
Usage: python scripts/explicit_time.py
"""
import json, math, os, re, sys
import numpy as np
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts"))
import run_eval as R  # noqa: E402

UNIT = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800,
        "month": 2629800, "year": 31557600, "decade": 315576000, "century": 3155760000}
NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
       "seven": 7, "eight": 8, "nine": 9, "ten": 10, "few": 3, "several": 4, "couple": 2}
U = r"(second|minute|hour|day|week|month|year|decade|centur)(y|ies|s)?"
P1 = re.compile(r"\bfor (?:the (?:last|past|next) )?(?:a )?(\d+|" + "|".join(NUM) + r")(?: of)? " + U + r"\b", re.I)
P2 = re.compile(r"\ball (day|night|week|month|year)\b", re.I)
P3 = re.compile(r"\b(forever|permanently)\b", re.I)

def explicit(s):
    m = P1.search(s)
    if m:
        n = m.group(1).lower(); n = float(n) if n.isdigit() else NUM[n]
        u = m.group(2).lower(); u = "century" if u.startswith("centur") else u
        return n * UNIT[u]
    m = P2.search(s)
    if m:
        w = m.group(1).lower(); return 43200 if w == "night" else UNIT[w]
    if P3.search(s):
        return 1000 * UNIT["year"]
    return None

items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
dev = [it for it in items if it["split"] == "dev" and len(it["labels"]) >= 2]
ex = [explicit(it["sentence"]) for it in dev]
hit = sum(e is not None for e in ex)
facts, its, pr = R.make_facts(dev, R.PRIMARY)
n = len(dev)
exf = [explicit(it["sentence"]) for it in its]
fix_tau = max(R.TAU_GRID, key=lambda t: R.bacc(facts, [t] * len(facts), n, pr))
tau = max(R.TAU_GRID, key=lambda t: R.bacc(facts, [e if e is not None else t for e in exf], n, pr))
cf = R.cluster_counts(facts, [fix_tau] * len(facts), n, pr)
ce = R.cluster_counts(facts, [e if e is not None else tau for e in exf], n, pr)
def ba(c):
    tp, fn, tn, fp = c.sum(0).astype(float); return 50 * (tp / (tp + fn) + tn / (tn + fp))
rng = np.random.default_rng(0); b = rng.integers(0, n, size=(2000, n))
d = [ba(ce[i]) - ba(cf[i]) for i in b]
print(f"dev statements with an explicit duration: {hit} of {n} ({100*hit/n:.1f}%)")
print(f"explicit-time policy: {ba(ce):.1f} vs one lifetime {ba(cf):.1f}; "
      f"difference {ba(ce)-ba(cf):+.1f} [{np.percentile(d,2.5):+.1f}, {np.percentile(d,97.5):+.1f}]")
print("examples:", [it["sentence"][:80] for it, e in zip(dev, ex) if e is not None][:5])
