"""Scoring with exact answers, and paired bootstrap intervals over statements.

For each policy we record, per probe, (gold, answer). From these:
  balanced accuracy = mean of (share of still-true probes answered "true",
                               share of ended probes answered "false")   [primary]
  accuracy          = share of probes answered correctly
  stale rate        = share of ended probes the memory still calls true
  forget rate       = share of still-true probes the memory already dropped
Intervals: resample sentences (all probes of all statements from one sentence move
together, since statements in a sentence share context and annotators), 2,000 times,
percentile 95% interval. Differences between two policies use the same resamples
(paired), so the interval of the difference is narrower than the two separate ones.
"""
import numpy as np

from . import stream


class Probes:
    """The stream's probes as arrays, so many lifetime settings can be scored fast.

    Same logic as stream.gold and stream.answer (tests/test_stream.py checks they agree).
    """

    def __init__(self, facts):
        self.d = np.array([f.probes for f in facts], dtype=float)            # delays
        life = np.array([f.lifetime for f in facts], dtype=float)[:, None]
        ann = np.array([f.announced for f in facts], dtype=bool)[:, None]
        self.gold = self.d < life
        self.closed = ann & (self.d >= life)                                   # contradiction seen
        last = np.zeros_like(self.d)
        for i, f in enumerate(facts):
            for r in f.rementions:
                last[i] = np.where(self.d[i] >= r, np.maximum(last[i], r), last[i])
        self.age = self.d - last                                               # time since last seen

    def answer(self, ttl, renew=True):
        """renew=False ignores re-mentions: the clock runs from when the fact was stored."""
        ttl = np.asarray(ttl, dtype=float)[:, None]
        return ~self.closed & ((self.age if renew else self.d) < ttl)


def probe_table(facts, ttl, probes=None, renew=True):
    """Arrays (n_facts, n_probes) of gold and answer."""
    pr = probes or Probes(facts)
    return pr.gold, pr.answer(ttl, renew)


def counts(g, a):
    """Per-fact confusion counts: tp, fn, tn, fp (shape n_facts x 4)."""
    return np.stack([(g & a).sum(1), (g & ~a).sum(1), (~g & ~a).sum(1), (~g & a).sum(1)], 1)


def metrics(c):
    tp, fn, tn, fp = c.sum(0).astype(float)
    pos, neg = tp + fn, tn + fp
    rt = tp / pos if pos else float("nan")
    rf = tn / neg if neg else float("nan")
    return {
        "balanced_accuracy": (rt + rf) / 2,
        "accuracy": (tp + tn) / (pos + neg),
        "stale_rate": fp / neg if neg else float("nan"),
        "forget_rate": fn / pos if pos else float("nan"),
    }


def bootstrap(count_by_policy, n_boot=2000, seed=0, ref=None, groups=None):
    """Point estimates and 95% intervals; with ref, also paired differences vs ref.

    groups: cluster id per row (e.g. sentence); whole clusters are resampled.
    """
    from .agreement import cluster_resample
    rng = np.random.default_rng(seed)
    n = next(iter(count_by_policy.values())).shape[0]
    if groups is None:
        groups = np.arange(n)
    idx = cluster_resample(np.asarray(groups), n_boot, rng)
    out = {}
    for name, c in count_by_policy.items():
        point = metrics(c)
        boots = [metrics(c[i]) for i in idx]
        res = {}
        for k, v in point.items():
            arr = np.array([b[k] for b in boots])
            res[k] = [v, float(np.percentile(arr, 2.5)), float(np.percentile(arr, 97.5))]
        if ref is not None and name != ref:
            r = count_by_policy[ref]
            diff = np.array([metrics(c[i])["balanced_accuracy"] - metrics(r[i])["balanced_accuracy"]
                             for i in idx])
            d0 = point["balanced_accuracy"] - metrics(r)["balanced_accuracy"]
            res["bacc_minus_" + ref] = [d0, float(np.percentile(diff, 2.5)),
                                        float(np.percentile(diff, 97.5))]
        out[name] = res
    return out
