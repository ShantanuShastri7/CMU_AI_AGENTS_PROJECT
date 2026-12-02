"""Tokens kept in the agent's context by an expiry policy, in the scripted stream.

A store is a block of statements (whole sentences, packed to at least `store_min`
statements). A snapshot is one store at one probe slot of one seed: every statement in it
has its own age, and the policy answers "still trusted?" for each. Kept = trusted.
Two readings of "tokens":
  threshold : every trusted statement is put in the context (no cap). Tokens = sum of the
              token lengths of all trusted statements.
  topk      : at most k trusted statements are put in the context, most recently seen
              first (smallest age). Tokens = sum of the lengths of those k.
A statement's length is the number of Qwen3 tokenizer tokens in its sentence.
"""
import numpy as np


def make_stores(groups, store_min, seed=0):
    """Pack whole sentence groups into stores of >= store_min statements (last one merged).

    groups: sentence id per statement. Returns a list of index arrays.
    """
    groups = np.asarray(groups)
    ids = list(dict.fromkeys(groups.tolist()))
    np.random.default_rng(seed).shuffle(ids)
    members = {g: np.flatnonzero(groups == g) for g in ids}
    stores, cur = [], []
    for g in ids:
        cur.extend(members[g].tolist())
        if len(cur) >= store_min:
            stores.append(np.array(cur))
            cur = []
    if cur:
        if stores:
            stores[-1] = np.concatenate([stores[-1], np.array(cur)])
        else:
            stores.append(np.array(cur))
    return stores


def snapshot_tokens(kept, age, length, k=None):
    """Tokens per snapshot. kept, age: (m, n_snap); length: (m,). k=None is the threshold reading."""
    if k is None:
        return (kept * length[:, None]).sum(0).astype(float)
    a = np.where(kept, age, np.inf)
    order = np.argsort(a, axis=0, kind="stable")[:k]
    ok = np.take_along_axis(kept, order, 0)
    return (ok * length[order]).sum(0).astype(float)


def boot_weights(n_units, n_boot, seed=0):
    rng = np.random.default_rng(seed)
    return rng.multinomial(n_units, np.full(n_units, 1.0 / n_units), size=n_boot).astype(float)


def bacc_from_counts(c):
    """c (..., 4): tp, fn, tn, fp summed counts -> balanced accuracy."""
    tp, fn, tn, fp = (c[..., i] for i in range(4))
    return (tp / (tp + fn) + tn / (tn + fp)) / 2


def equal_accuracy(counts, tok, nsnap, W, target_idx, margin):
    """Tokens per snapshot at the cheapest parameter whose balanced accuracy stays within `margin`
    of the reference policy, per bootstrap resample.

    counts (P, U, 4), tok (P, U) per-store sums, nsnap (U,), W (B, U) resample weights,
    target_idx: parameter index of the reference policy (its tuned value) in the same arrays.
    Returns (B,) tokens per snapshot, NaN where no parameter reaches the target.
    """
    cb = np.einsum("bu,puc->bpc", W, counts)
    acc = bacc_from_counts(cb)                                   # (B, P)
    tk = np.einsum("bu,pu->bp", W, tok) / (W @ nsnap)[:, None]
    ref = acc[:, [target_idx]]
    ok = acc >= ref - margin - 1e-12
    cost = np.where(ok, tk, np.inf).min(1)
    return np.where(np.isfinite(cost), cost, np.nan)
