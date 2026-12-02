"""Seeded scripted fact stream with exact answers.

Each labelled statement becomes one stored fact. For each fact the generator draws:
  - its true lifetime L: pick one human annotator at random (the "truth annotator"),
    take that annotator's duration bucket, and draw L log-uniformly inside it;
  - whether its end is announced (probability p_announce). An announced end is an
    explicit contradiction that arrives exactly at time L;
  - whether it is re-mentioned while still true (probability p_remention), at a time
    drawn uniformly inside its life;
  - n_probes probe delays, log-uniform between delay_min and delay_max seconds after
    the fact was stored.
The gold answer to a probe at delay d is exact: the fact is still true iff d < L.

Every fact starts at time 0 on its own timeline; facts do not interact.
"""
import math
import random
from dataclasses import dataclass, field

from . import buckets


@dataclass
class StreamConfig:
    seed: int = 0
    p_announce: float = 0.0
    p_remention: float = 0.3
    n_probes: int = 4
    delay_min: float = buckets.MIN          # 1 minute
    delay_max: float = 10 * buckets.YEAR    # 10 years


@dataclass
class Fact:
    item_id: str
    lifetime: float               # true lifetime in seconds (inf = never ends)
    truth_annotator: int          # position in the item's label list
    announced: bool               # end arrives as an explicit contradiction
    rementions: list = field(default_factory=list)  # times the fact was said again
    probes: list = field(default_factory=list)      # probe delays in seconds


def generate(items, cfg):
    rng = random.Random(cfg.seed)
    facts = []
    lo, hi = math.log(cfg.delay_min), math.log(cfg.delay_max)
    for it in items:
        a = rng.randrange(len(it["labels"]))
        life = buckets.sample(it["labels"][a], rng)
        announced = rng.random() < cfg.p_announce
        rem = []
        if rng.random() < cfg.p_remention:
            if math.isinf(life):
                rem.append(math.exp(rng.uniform(lo, hi)))
            else:
                rem.append(rng.random() * life)
        probes = [math.exp(rng.uniform(lo, hi)) for _ in range(cfg.n_probes)]
        facts.append(Fact(it["id"], life, a, announced, rem, probes))
    return facts


def gold(fact, d):
    return d < fact.lifetime


def answer(fact, d, ttl):
    """What a memory with per-fact lifetime estimate `ttl` says at delay d.

    True = "still true". Every policy sees announced ends (reactive closure).
    A re-mention before d restarts the clock.
    """
    if fact.announced and d >= fact.lifetime:
        return False
    last = max([0.0] + [r for r in fact.rementions if r <= d])
    return (d - last) < ttl
