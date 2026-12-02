"""Analysis of the rater pilot: agreement per question and the comparison between the two questions.

Data: arrays of shape (n_raters, n_items) of bucket indices 0-10, NaN = not answered.
  agreement : Krippendorff's alpha (ordinal by default; interval and nominal also available),
              mean absolute bucket gap over rater pairs, share of rater pairs within one bucket.
  comparison: item means of question 2 minus question 1 (paired over items), the gap between a rater's two
              answers compared with the gap between two raters on the same question, rank correlation of
              item means, Wilcoxon signed-rank on item differences.
Intervals: percentile 95% over resamples of items (the raters stay fixed).
"""
import csv
import itertools

import numpy as np
from scipy.stats import spearmanr, wilcoxon

from . import buckets

K = len(buckets.NAMES)


def _delta2(n_c, metric):
    """Squared distance matrix between the K categories given category totals n_c."""
    idx = np.arange(K)
    if metric == "nominal":
        return (idx[:, None] != idx[None, :]).astype(float)
    if metric == "interval":
        return (idx[:, None] - idx[None, :]).astype(float) ** 2
    if metric == "ordinal":
        cum = np.cumsum(n_c)
        d = np.zeros((K, K))
        for c in range(K):
            for k in range(K):
                lo, hi = min(c, k), max(c, k)
                s = cum[hi] - (cum[lo - 1] if lo > 0 else 0)
                d[c, k] = (s - (n_c[c] + n_c[k]) / 2) ** 2 if c != k else 0.0
        return d
    raise ValueError(metric)


def alpha(data, metric="ordinal"):
    """Krippendorff's alpha. data: (raters, items), NaN missing. NaN if no variation to explain."""
    data = np.asarray(data, dtype=float)
    o = np.zeros((K, K))
    for u in range(data.shape[1]):
        v = data[:, u]
        v = v[~np.isnan(v)].astype(int)
        m = len(v)
        if m < 2:
            continue
        for a, b in itertools.permutations(range(m), 2):
            o[v[a], v[b]] += 1.0 / (m - 1)
    n_c = o.sum(1)
    n = n_c.sum()
    if n <= 1:
        return float("nan")
    d = _delta2(n_c, metric)
    do = (o * d).sum() / n
    de = (np.outer(n_c, n_c) * d).sum() / (n * (n - 1))
    return float("nan") if de == 0 else float(1 - do / de)


def pair_gaps(data):
    """(mean |gap| in buckets, share within one bucket) over all rater pairs on the same item."""
    data = np.asarray(data, dtype=float)
    g = []
    for a, b in itertools.combinations(range(data.shape[0]), 2):
        ok = ~np.isnan(data[a]) & ~np.isnan(data[b])
        g += list(np.abs(data[a][ok] - data[b][ok]))
    g = np.array(g)
    return (float(g.mean()), float((g <= 1).mean())) if len(g) else (float("nan"), float("nan"))


def cross_gap(q1, q2):
    """Mean |q1 - q2| for the same rater on the same item."""
    d = np.abs(np.asarray(q1, float) - np.asarray(q2, float))
    return float(np.nanmean(d))


def compare(q1, q2):
    """Point estimates for the comparison between the two questions."""
    q1, q2 = np.asarray(q1, float), np.asarray(q2, float)
    m1, m2 = np.nanmean(q1, 0), np.nanmean(q2, 0)
    diff = m2 - m1
    med1, med2 = np.nanmedian(q1, 0), np.nanmedian(q2, 0)
    within_q1, _ = pair_gaps(q1)
    within_q2, _ = pair_gaps(q2)
    cg = cross_gap(q1, q2)
    return {"mean_diff": float(np.nanmean(diff)),
            "spearman_item_means": float(spearmanr(m1, m2).statistic) if m1.std() > 0 and m2.std() > 0 else float("nan"),
            "share_items_median_within1": float((np.abs(med2 - med1) <= 1).mean()),
            "share_items_q2_longer": float((diff > 0).mean()),
            "cross_question_gap": cg,
            "between_rater_gap_q1": within_q1, "between_rater_gap_q2": within_q2,
            "cross_to_between_ratio": float(cg / np.mean([within_q1, within_q2]))}


def wilcoxon_p(q1, q2):
    d = np.nanmean(np.asarray(q2, float), 0) - np.nanmean(np.asarray(q1, float), 0)
    if np.all(d == 0):
        return 1.0
    return float(wilcoxon(d).pvalue)


def boot_ci(fn, items_arrays, n_boot=2000, seed=0):
    """fn(*arrays) -> float; resample items (columns) together. Returns (estimate, lo, hi)."""
    rng = np.random.default_rng(seed)
    n = items_arrays[0].shape[1]
    est = fn(*items_arrays)
    vals = []
    for _ in range(n_boot):
        i = rng.integers(0, n, n)
        v = fn(*[a[:, i] for a in items_arrays])
        if np.isfinite(v):
            vals.append(v)
    vals = np.array(vals)
    return (float(est), float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))) if len(vals) else (est, float("nan"), float("nan"))


def analyse(q1, q2, gate=None, n_boot=2000):
    """Full table of the pilot. gate: (raters, items) array of 0 (ongoing state) / 1 (past event) or None."""
    q1, q2 = np.asarray(q1, float), np.asarray(q2, float)
    out = {"n_raters": int(q1.shape[0]), "n_items": int(q1.shape[1])}
    for name, q in (("q1", q1), ("q2", q2)):
        out[f"alpha_ordinal_{name}"] = boot_ci(lambda x: alpha(x, "ordinal"), [q], n_boot)
        out[f"alpha_interval_{name}"] = boot_ci(lambda x: alpha(x, "interval"), [q], n_boot)
        out[f"gap_{name}"] = boot_ci(lambda x: pair_gaps(x)[0], [q], n_boot)
        out[f"within1_{name}"] = boot_ci(lambda x: pair_gaps(x)[1], [q], n_boot)
    out["mean_diff_q2_minus_q1"] = boot_ci(lambda a, b: compare(a, b)["mean_diff"], [q1, q2], n_boot)
    out["cross_to_between_ratio"] = boot_ci(lambda a, b: compare(a, b)["cross_to_between_ratio"], [q1, q2], n_boot)
    out["spearman_item_means"] = boot_ci(lambda a, b: compare(a, b)["spearman_item_means"], [q1, q2], n_boot)
    out["share_items_median_within1"] = boot_ci(lambda a, b: compare(a, b)["share_items_median_within1"], [q1, q2], n_boot)
    out["wilcoxon_p_item_diff"] = wilcoxon_p(q1, q2)
    if gate is not None:
        g = np.asarray(gate, float)
        out["alpha_nominal_gate"] = boot_ci(lambda x: _alpha_gate(x), [g], n_boot)
        major = np.nanmean(g, 0) > 0.5
        for lab, mask in (("past", major), ("state", ~major)):
            if mask.sum() >= 2:
                c = compare(q1[:, mask], q2[:, mask])
                out[f"mean_diff_{lab}_items"] = {"n_items": int(mask.sum()), "value": c["mean_diff"]}
    return out


def _alpha_gate(g):
    """Nominal alpha for the 0/1 gate (uses categories 0 and 1 of the shared K x K machinery)."""
    return alpha(g, "nominal")


def load_long(path):
    """CSV with columns rater,item,gate,q1,q2 (answers as bucket names or indices). Returns arrays and ids."""
    rows = list(csv.DictReader(open(path)))
    raters = sorted({r["rater"] for r in rows})
    items = sorted({r["item"] for r in rows})
    ri, ii = {r: i for i, r in enumerate(raters)}, {c: i for i, c in enumerate(items)}
    q1 = np.full((len(raters), len(items)), np.nan)
    q2, gate = q1.copy(), q1.copy()
    for r in rows:
        a, b = ri[r["rater"]], ii[r["item"]]
        q1[a, b] = _bucket(r["q1"])
        q2[a, b] = _bucket(r["q2"])
        g = r.get("gate", "").strip().lower()
        gate[a, b] = {"state": 0, "past": 1}.get(g, np.nan)
    return q1, q2, gate, raters, items


def _bucket(s):
    s = (s or "").strip().lower()
    if s == "":
        return np.nan
    if s.isdigit():
        return float(int(s))
    return float(buckets.INDEX[s])
