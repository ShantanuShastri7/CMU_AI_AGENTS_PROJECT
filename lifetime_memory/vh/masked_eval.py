"""Scoring for masked-update probes: no-model predictors, leave-one-persona-out tuning, pair-level balanced accuracy.

A probe answers "does the earlier value still hold at the question date". Pairs (one masked, one control)
are the scoring unit; a pair's score is (1 - answered_holds[masked] + answered_holds[control]) / 2, so balanced
accuracy is the mean of pair scores. Bands are the masked partner's gap band. Intervals: percentile 95% over
resampled personas (cluster) and over resampled pairs (memory level).
Predictors read vh.masked.method_input(rec) only. `oracle` is the single function that reads gold (plumbing test).
"""
import math
from collections import defaultdict

import numpy as np

from . import buckets, masked, predictors

DAY = 86400.0


def gap_days(inp):
    q, a = inp["q_date"], inp["add_date"]
    if "T" in q or "T" in a:
        import datetime as dt
        return (dt.datetime.fromisoformat(q) - dt.datetime.fromisoformat(a)).total_seconds() / DAY
    import datetime as dt
    return float((dt.date.fromisoformat(q) - dt.date.fromisoformat(a)).days)


def group_pairs(recs):
    """pair_id -> (masked_rec, control_rec), in file order."""
    by = defaultdict(dict)
    for r in recs:
        by[r["meta"]["pair_id"]][r["gold"]["class"]] = r
    return [(v["masked"], v["control"]) for v in by.values() if "masked" in v and "control" in v]


# ----------------------------------------------------------------------------- predictors

class Predictor:
    """name, tuned params, holds(inp, ctx) -> bool. `fit(train_pairs)` returns a fitted copy."""
    name = ""
    needs = ()

    def fit(self, pairs, ctx):
        return self

    def holds(self, inp, ctx):
        raise NotImplementedError


class Never(Predictor):
    name = "never_expire"

    def holds(self, inp, ctx):
        return True


class Always(Predictor):
    name = "always_expire"

    def holds(self, inp, ctx):
        return False


def _best_thresholds(cand_sorted, gaps_ctrl, gaps_mask):
    """Index of the threshold (answer holds iff gap < tau) with the highest control-yes minus masked-yes.

    Ties: median of the maximising thresholds.
    """
    gc, gm = np.sort(gaps_ctrl), np.sort(gaps_mask)
    score = (np.searchsorted(gc, cand_sorted, side="left") - np.searchsorted(gm, cand_sorted, side="left"))
    best = np.flatnonzero(score == score.max())
    return cand_sorted[best[len(best) // 2]]


def _cands(gaps):
    u = sorted(set(gaps))
    return np.array([0.0] + [g + 0.5 for g in u] + [math.inf])


class Fixed(Predictor):
    """One lifetime in days for every statement."""
    name = "one_tuned_lifetime"

    def __init__(self, tau=math.inf):
        self.tau = tau

    def fit(self, pairs, ctx):
        gm = [gap_days(m["input"]) for m, _ in pairs]
        gc = [gap_days(c["input"]) for _, c in pairs]
        return Fixed(_best_thresholds(_cands(gm + gc), gc, gm))

    def tau_days(self, inp):
        return self.tau

    def holds(self, inp, ctx):
        return gap_days(inp) < self.tau


class ByKey(Predictor):
    """One lifetime per value of a field (cls: activity/preference/goal; kind: item category)."""

    def __init__(self, field, taus=None):
        self.field, self.taus = field, taus or {}
        self.name = {"cls": "per_class_lifetime", "kind": "per_kind_lifetime"}[field]

    def fit(self, pairs, ctx):
        by = defaultdict(lambda: ([], []))
        for m, c in pairs:
            by[m["input"][self.field]][0].append(gap_days(m["input"]))
            by[c["input"][self.field]][1].append(gap_days(c["input"]))
        taus = {}
        for k, (gm, gc) in by.items():
            taus[k] = _best_thresholds(_cands(gm + gc), gc, gm)
        return ByKey(self.field, taus)

    def tau_days(self, inp):
        return self.taus.get(inp[self.field], math.inf)

    def holds(self, inp, ctx):
        return gap_days(inp) < self.tau_days(inp)


class WordPrior(Predictor):
    """UDS-Time lexical table on the statement's head word; lifetime = bucket point x exp(shift) (shift tuned)."""
    name = "word_prior"

    def __init__(self, table, glob, shift=0.0):
        self.table, self.glob, self.shift = table, glob, shift

    def tau_days(self, inp, shift=None):
        h = masked.head_word(inp)
        if h is None:
            return None
        b = self.table.get(h, self.glob)
        return buckets.point(b) / DAY * math.exp(self.shift if shift is None else shift)

    def fit(self, pairs, ctx, grid=None):
        grid = np.linspace(-30, 30, 241) if grid is None else grid
        best, best_s = [], -1e9
        for sh in grid:
            s = 0
            for m, c in pairs:
                tm, tc = self.tau_days(m["input"], sh), self.tau_days(c["input"], sh)
                s += (gap_days(c["input"]) < tc) - (gap_days(m["input"]) < tm)
            if s > best_s + 1e-9:
                best, best_s = [sh], s
            elif abs(s - best_s) <= 1e-9:
                best.append(sh)
        return WordPrior(self.table, self.glob, best[len(best) // 2])

    def holds(self, inp, ctx):
        t = self.tau_days(inp)
        return True if t is None else gap_days(inp) < t


class NewestFirst(Predictor):
    """Keep the memory while fewer than k newer memory sessions are visible; k tuned."""
    name = "newest_first"

    def __init__(self, k=math.inf):
        self.k = k

    @staticmethod
    def newer(rec, ctx):
        ctx.set_record(rec)
        return ctx.newer_visible(masked.method_input(rec))

    def fit(self, pairs, ctx):
        nm = [self.newer(m, ctx) for m, _ in pairs]
        nc = [self.newer(c, ctx) for _, c in pairs]
        cand = np.array([0.0] + [g + 0.5 for g in sorted(set(nm + nc))] + [math.inf])
        # holds iff newer < k : same threshold search on the newer-count axis
        k = _best_thresholds(cand, nc, nm)
        return NewestFirst(k)

    def holds(self, inp, ctx):
        return ctx.newer_visible(inp) < self.k


class Oracle(Predictor):
    """Knows the replacement date. Plumbing test only: reads gold."""
    name = "endpoint_oracle"

    def holds_rec(self, rec):
        return rec["gold"]["replace_date"] is None


# ----------------------------------------------------------------------------- context

class Ctx:
    """Per-timeline session metadata for history baselines. Only visible sessions are ever consulted."""

    def __init__(self, sessions_by_key=None, lme=None):
        self.sessions = sessions_by_key or {}
        self.lme = lme or {}
        self._cache = {}
        self.current = None

    def set_record(self, rec):
        self.current = rec

    def newer_visible(self, inp):
        rec = self.current
        key = (rec["set"], rec["persona"])
        if rec["set"] == "lme":
            x = self.lme[rec["persona"]]
            at = masked.parse_lme_date(x["haystack_dates"][x["haystack_session_ids"].index(inp["add_session"])])
            return sum(1 for i in inp["visible"] if masked.parse_lme_date(x["haystack_dates"][i]) > at)
        sess = self.sessions[key]
        ids = set(masked.visible_session_ids(sess, inp))
        return sum(1 for s in sess if s["session_id"] in ids and s["session_id"] > inp["add_session"]
                   and s["operation"] == "add")


# ----------------------------------------------------------------------------- running and scoring

def predict_all(pred, recs, ctx):
    out = {}
    for r in recs:
        ctx.set_record(r)
        if isinstance(pred, Oracle):
            out[r["id"]] = pred.holds_rec(r)
        else:
            out[r["id"]] = bool(pred.holds(masked.method_input(r), ctx))
    return out


def lopo_predictions(pred, pairs, ctx):
    """Tune on the other personas, predict the held-out one. Untuned predictors just predict."""
    pers = sorted({m["persona"] for m, _ in pairs})
    out = {}
    for p in pers:
        tr = [x for x in pairs if x[0]["persona"] != p]
        te = [x for x in pairs if x[0]["persona"] == p]
        f = pred.fit(tr, ctx) if len(pers) > 1 else pred
        out.update(predict_all(f, [r for pair in te for r in pair], ctx))
    return out


def pair_scores(pairs, pred_map):
    """Array of pair scores in [0, 1]."""
    return np.array([(1 - pred_map[m["id"]] + pred_map[c["id"]]) / 2.0 for m, c in pairs])


def band_ids(pairs):
    return np.array([m["meta"]["pair_band"] for m, _ in pairs])


def persona_ids(pairs):
    return np.array([m["persona"] for m, _ in pairs])


def ba(scores, mask=None):
    s = scores if mask is None else scores[mask]
    return 100.0 * s.mean() if len(s) else float("nan")


def boot(scores_list, pairs, n=2000, seed=1768, by="persona", band=None):
    """95% percentile intervals of the mean of each score vector, and of every pairwise difference to the first.

    scores_list: list of arrays aligned with pairs. Returns (ci for each, ci of difference vs index 0 for the rest).
    by='persona' resamples personas (all their pairs); by='pair' resamples pairs.
    """
    rng = np.random.default_rng(seed)
    S = np.stack(scores_list)  # (k, n)
    sel = np.arange(S.shape[1]) if band is None else np.flatnonzero(band_ids(pairs) == band)
    S = S[:, sel]
    pers = persona_ids(pairs)[sel]
    if by == "pair":
        idx = rng.integers(0, S.shape[1], size=(n, S.shape[1]))
        M = S[:, idx].mean(2)  # (k, n)
    else:
        up = sorted(set(pers))
        sums = np.stack([S[:, pers == p].sum(1) for p in up], 1)  # (k, P)
        cnt = np.array([(pers == p).sum() for p in up], dtype=float)
        draw = rng.integers(0, len(up), size=(n, len(up)))
        tot = cnt[draw].sum(1)
        M = np.stack([sums[i][draw].sum(1) / tot for i in range(S.shape[0])])
    ci = [tuple(100 * np.percentile(M[i], [2.5, 97.5])) for i in range(M.shape[0])]
    di = [tuple(100 * np.percentile(M[i] - M[0], [2.5, 97.5])) for i in range(1, M.shape[0])]
    return ci, di


# ----------------------------------------------------------------------------- model readouts (cached replies)

class ModelBucket(Predictor):
    """A cached duration reply (bucket index per record id) turned into a lifetime: bucket point x exp(shift), shift tuned.

    buckets: record id -> bucket index or None (unparsed: treated as the global median bucket, passed as `glob`).
    """

    def __init__(self, name, bucket_by_id, glob, shift=0.0):
        self.name, self.b, self.glob, self.shift = name, bucket_by_id, glob, shift

    def tau_for_id(self, rid, shift=None):
        b = self.b.get(rid)
        b = self.glob if b is None else b
        return buckets.point(b) / DAY * math.exp(self.shift if shift is None else shift)

    def fit(self, pairs, ctx, grid=None):
        grid = np.linspace(-30, 30, 241) if grid is None else grid
        best, best_s = [], -1e9
        for sh in grid:
            s = 0
            for m, c in pairs:
                s += (gap_days(c["input"]) < self.tau_for_id(c["id"], sh)) - (gap_days(m["input"]) < self.tau_for_id(m["id"], sh))
            if s > best_s + 1e-9:
                best, best_s = [sh], s
            elif abs(s - best_s) <= 1e-9:
                best.append(sh)
        return ModelBucket(self.name, self.b, self.glob, best[len(best) // 2])

    def tau_days(self, inp, ctx=None):
        return None

    def holds(self, inp, ctx):
        return gap_days(inp) < self.tau_for_id(ctx.current["id"])


class ReadTime(Predictor):
    """Model reads statement and both dates, answers yes/no. Unparsed replies count as 'holds'. No fitting."""
    name = "read_time_baseline"

    def __init__(self, yes_by_id):
        self.y = yes_by_id

    def holds(self, inp, ctx):
        v = self.y.get(ctx.current["id"])
        return True if v is None else v


class KindInferred(ByKey):
    """Per-kind lifetimes fitted on the benchmark's kind, applied to the kind a model read from the statement."""
    name = "per_kind_inferred_by_model"

    def __init__(self, kind_by_id, taus=None):
        super().__init__("kind", taus)
        self.name = "per_kind_inferred_by_model"
        self.kind_by_id = kind_by_id

    def fit(self, pairs, ctx):
        return KindInferred(self.kind_by_id, ByKey("kind").fit(pairs, ctx).taus)

    def tau_for(self, rid):
        return self.taus.get(self.kind_by_id.get(rid), math.inf)

    def holds(self, inp, ctx):
        return gap_days(inp) < self.tau_for(ctx.current["id"])


class ModelBucketUnshifted(ModelBucket):
    """Same readout with the bucket midpoint taken literally (shift 0): no fitting on any Memora data."""

    def fit(self, pairs, ctx):
        return self
