"""Turn a cached LLM reply into one duration bucket (the loop's constrained file).

Input: reply dict with "text" (greedy reply) and "top" (first-token string -> log-prob, top 20).
Output: bucket index 0-10, or None when nothing maps to a bucket.
"""
import math

from . import buckets, prompt


def _match(tok):
    t = tok.strip().strip("_*[").lower()
    if len(t) < 2:
        return None
    hits = [i for i, n in enumerate(buckets.NAMES) if n.startswith(t)]
    return hits[0] if len(hits) == 1 else None


def _dist(reply):
    ps = [0.0] * len(buckets.NAMES)
    for tok, lp in (reply.get("top") or {}).items():
        i = _match(tok)
        if i is not None:
            ps[i] += math.exp(lp)
    return ps

def bucket(reply):
    ps = _dist(reply)
    s = sum(ps)
    if s == 0:
        return prompt.parse(reply.get('text', ''))
    return int(round(sum(i * p for i, p in enumerate(ps)) / s))
