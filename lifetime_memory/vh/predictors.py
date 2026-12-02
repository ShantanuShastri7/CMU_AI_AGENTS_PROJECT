"""Lifetime predictors. Each one maps a stored fact to a lifetime estimate (seconds).

never        : infinity. The memory only drops a fact on an explicit contradiction.
always       : zero. The memory never trusts a stored fact after storing it.
fixed(tau)   : one lifetime for every fact; tau is tuned on dev.
lexical      : median human bucket of the predicate's lemma in the train split,
               backing off to the global train median for unseen lemmas.
type         : median human bucket per UDS genericity type (dynamic x particular x
               hypothetical, from the dataset's own annotations) in the train split.
llm          : the bucket an LLM predicted for the statement (cached predictions).
human_other  : median bucket of the other annotators (not the truth annotator).
               A human-agreement reference, not a deployable system.
Bucket outputs become seconds through buckets.point (geometric midpoint), times
exp(shift). `shift` is one number per predictor, tuned on dev exactly as the fixed
lifetime is, so every non-trivial policy gets the same one-parameter tuning budget.
"""
import math
from collections import defaultdict

from . import buckets


def median_bucket(labels):
    s = sorted(labels)
    return s[(len(s) - 1) // 2]  # lower median for even counts


def lexical_table(train_items):
    by_lemma = defaultdict(list)
    allv = []
    for it in train_items:
        m = median_bucket(it["labels"])
        by_lemma[it["lemma"]].append(m)
        allv.append(m)
    table = {k: median_bucket(v) for k, v in by_lemma.items()}
    return table, median_bucket(allv)


def _type_key(it):
    return (it.get("dynamic"), it.get("particular"), it.get("hypothetical"))


def type_table(train_items):
    by = defaultdict(list)
    allv = []
    for it in train_items:
        m = median_bucket(it["labels"])
        by[_type_key(it)].append(m)
        allv.append(m)
    return {k: median_bucket(v) for k, v in by.items()}, median_bucket(allv)


def bucket_predictions(name, items, facts=None, train_items=None, llm=None):
    """Bucket index per item (or None for never/always/fixed, which have no bucket)."""
    if name == "lexical":
        table, glob = lexical_table(train_items)
        return [table.get(it["lemma"], glob) for it in items]
    if name == "type":
        table, glob = type_table(train_items)
        return [table.get(_type_key(it), glob) for it in items]
    if name == "llm":
        return [llm[it["id"]] for it in items]
    if name == "human_other":
        out = []
        for it, f in zip(items, facts):
            rest = [b for i, b in enumerate(it["labels"]) if i != f.truth_annotator]
            out.append(median_bucket(rest))
        return out
    raise ValueError(name)


def ttls(name, items, facts, train_items=None, llm=None, tau=None, shift=0.0):
    if name == "never":
        return [math.inf] * len(items)
    if name == "always":
        return [0.0] * len(items)
    if name == "fixed":
        return [tau] * len(items)
    bs = bucket_predictions(name, items, facts, train_items, llm)
    k = math.exp(shift)
    return [buckets.point(b) * k for b in bs]
