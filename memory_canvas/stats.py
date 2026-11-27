"""Small-sample statistics for paired variant comparisons (standard library only)."""
from __future__ import annotations

from collections import defaultdict
from math import comb, sqrt

from .metrics import cluster_bootstrap


def wilson(successes: int, n: int, z: float = 1.959964) -> list[float] | None:
    if n == 0:
        return None
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [max(0.0, centre - half), min(1.0, centre + half)]


def mcnemar_exact(left_only: int, right_only: int) -> float:
    """Two-sided exact McNemar p-value from the two discordant counts."""
    n = left_only + right_only
    if n == 0:
        return 1.0
    k = min(left_only, right_only)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    order = sorted(pvalues, key=lambda k: pvalues[k])
    adjusted, running = {}, 0.0
    for rank, key in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * pvalues[key]))
        adjusted[key] = running
    return adjusted


def paired(left: dict, right: dict, clusters: dict, repetitions=2000, seed=42) -> dict:
    """Compare two binary outcomes on the same keys.

    left/right map key -> 0/1 (or bool); clusters maps key -> independence unit
    (history for LongMemEval, probe for the silent-expiration set). The interval
    is the harness's history-level paired bootstrap, resampling clusters.
    """
    keys = sorted(set(left) & set(right))
    if not keys:
        return {'paired': 0}
    a = {k: float(left[k]) for k in keys}
    b = {k: float(right[k]) for k in keys}
    left_only = sum(1 for k in keys if a[k] == 1 and b[k] == 0)
    right_only = sum(1 for k in keys if a[k] == 0 and b[k] == 1)
    grouped = defaultdict(list)
    for k in keys:
        grouped[clusters[k]].append(a[k] - b[k])
    return {'paired': len(keys), 'clusters': len(grouped),
            'left_rate': sum(a.values()) / len(keys), 'right_rate': sum(b.values()) / len(keys),
            **cluster_bootstrap(grouped, repetitions, seed),
            'discordant_left_only': left_only, 'discordant_right_only': right_only,
            'mcnemar_exact_p': mcnemar_exact(left_only, right_only)}
