"""Checks: vectorised probe scoring equals the per-probe definition; gold is exact."""
import json, math, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import buckets, score, stream


def fake_items(n=300):
    rng = random.Random(1)
    return [{"id": f"x{i}", "labels": [rng.randrange(11) for _ in range(3)]} for i in range(n)]


def test_vectorised_matches_definition():
    items = fake_items()
    for p in (0.0, 0.5, 1.0):
        facts = stream.generate(items, stream.StreamConfig(seed=3, p_announce=p, p_remention=0.5))
        rng = random.Random(0)
        ttl = [rng.choice([0.0, math.inf, 10.0 ** rng.uniform(0, 10)]) for _ in facts]
        g, a = score.probe_table(facts, ttl)
        for i, (f, t) in enumerate(zip(facts, ttl)):
            for j, d in enumerate(f.probes):
                assert g[i, j] == stream.gold(f, d)
                assert a[i, j] == stream.answer(f, d, t)


def test_lifetime_inside_truth_bucket():
    items = fake_items()
    facts = stream.generate(items, stream.StreamConfig(seed=0))
    for it, f in zip(items, facts):
        b = it["labels"][f.truth_annotator]
        lo, hi = buckets.BOUNDS[b]
        assert lo <= f.lifetime < hi or (math.isinf(hi) and math.isinf(f.lifetime))


def test_remention_while_true():
    facts = stream.generate(fake_items(), stream.StreamConfig(seed=0, p_remention=1.0))
    for f in facts:
        assert all(r < f.lifetime for r in f.rementions)


def test_seeded():
    a = stream.generate(fake_items(), stream.StreamConfig(seed=7))
    b = stream.generate(fake_items(), stream.StreamConfig(seed=7))
    assert [x.probes for x in a] == [x.probes for x in b]


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
