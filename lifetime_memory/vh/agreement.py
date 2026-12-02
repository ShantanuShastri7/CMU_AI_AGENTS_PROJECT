"""How well a predictor's bucket matches human duration judgments.

The reference is one held-out annotator at a time. For every statement with at least
two annotators and for each annotator j:
  human reference : median bucket of the other annotators, compared with annotator j
                  (a reference, not an upper bound: a model can beat one noisy annotator)
  predictor     : the predictor's bucket, compared with annotator j
Metrics (averaged over all (statement, annotator) pairs, statements weighted equally):
  mae      : mean absolute distance in buckets (lower is better)
  exact    : share with the same bucket
  within1  : share at most one bucket apart
And over statements: Spearman correlation between the predictor's bucket and the
median of all annotators.
Intervals: 2,000 bootstrap resamples of sentences (clusters), percentile 95%.
Each statement's own annotator labels are deduplicated by annotator id in the source.
"""
import numpy as np
from scipy.stats import spearmanr

from .predictors import median_bucket


def _per_item(items, preds):
    """Per-item mean of |err|, exact, within1 over held-out annotators; reference likewise."""
    rows, keep = [], []
    for it, p in zip(items, preds):
        L = it["labels"]
        if len(L) < 2:
            continue
        pe, he = [], []
        for j, lab in enumerate(L):
            rest = [b for i, b in enumerate(L) if i != j]
            pe.append(abs(p - lab))
            he.append(abs(median_bucket(rest) - lab))
        pe, he = np.array(pe), np.array(he)
        keep.append(it)
        rows.append([pe.mean(), (pe == 0).mean(), (pe <= 1).mean(),
                     he.mean(), (he == 0).mean(), (he <= 1).mean(),
                     p, median_bucket(L)])
    return np.array(rows, dtype=float), keep


def sentence_groups(items):
    """Group index per item: items from the same sentence share a group."""
    ids = {}
    return np.array([ids.setdefault(it["id"].split("-semantics")[0], len(ids)) for it in items])


def cluster_resample(groups, n_boot, rng):
    """Index arrays that resample whole groups with replacement."""
    members = [np.flatnonzero(groups == g) for g in range(groups.max() + 1)]
    out = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(members), size=len(members))
        out.append(np.concatenate([members[g] for g in pick]))
    return out


def evaluate(items, preds, n_boot=2000, seed=0):
    R, keep = _per_item(items, preds)
    names = ["mae", "exact", "within1", "human_mae", "human_exact", "human_within1"]
    rng = np.random.default_rng(seed)
    idx = cluster_resample(sentence_groups(keep), n_boot, rng)
    out = {"n_statements": int(len(R))}
    for k, name in enumerate(names):
        v = R[:, k].mean()
        b = np.array([R[i, k].mean() for i in idx])
        out[name] = [float(v), float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))]
    gap = R[:, 0] - R[:, 3]
    gb = np.array([gap[i].mean() for i in idx])
    out["mae_minus_human"] = [float(gap.mean()), float(np.percentile(gb, 2.5)),
                              float(np.percentile(gb, 97.5))]
    rho = spearmanr(R[:, 6], R[:, 7]).statistic if R[:, 6].std() > 0 else float("nan")
    out["spearman_vs_median"] = float(rho) if np.isfinite(rho) else float("nan")
    return out
