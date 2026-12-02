import itertools, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import rater_analysis as ra


def alpha_bruteforce(data, delta):
    """Krippendorff's definition by explicit enumeration of pairs of values."""
    data = np.asarray(data, float)
    vals = [data[:, u][~np.isnan(data[:, u])] for u in range(data.shape[1])]
    vals = [v for v in vals if len(v) >= 2]
    n = sum(len(v) for v in vals)
    do = sum(sum(delta(a, b) for a, b in itertools.permutations(v, 2)) / (len(v) - 1) for v in vals) / n
    allv = np.concatenate(vals)
    de = sum(delta(a, b) for a, b in itertools.permutations(allv, 2)) / (n * (n - 1))
    return 1 - do / de


def test_interval_and_nominal_match_definition_with_missing():
    rng = np.random.default_rng(0)
    d = rng.integers(0, 11, size=(4, 12)).astype(float)
    d[rng.random(d.shape) < 0.15] = np.nan
    assert abs(ra.alpha(d, "interval") - alpha_bruteforce(d, lambda a, b: (a - b) ** 2)) < 1e-9
    assert abs(ra.alpha(d, "nominal") - alpha_bruteforce(d, lambda a, b: float(a != b))) < 1e-9


def test_ordinal_hand_example():
    # two raters, three items. Item pairs (0,1), (1,2), (2,2): values 0,1,1,2,2,2 -> n0=1, n1=2, n2=3, n=6.
    # ordinal delta^2: (0,1) = 1.5^2, (1,2) = 2.5^2, (0,2) = (1+2+3-(1+3)/2)^2 = 4^2
    d = np.array([[0, 1, 2], [1, 2, 2]], float)
    do = (2 * 1.5 ** 2 + 2 * 2.5 ** 2) / 6
    de = (2 * 1 * 2 * 1.5 ** 2 + 2 * 2 * 3 * 2.5 ** 2 + 2 * 1 * 3 * 4 ** 2) / (6 * 5)
    assert abs(ra.alpha(d, "ordinal") - (1 - do / de)) < 1e-9


def test_perfect_and_chance():
    rng = np.random.default_rng(1)
    base = rng.integers(0, 11, size=40).astype(float)
    assert ra.alpha(np.tile(base, (3, 1)), "ordinal") == 1.0
    rand = rng.integers(0, 11, size=(3, 400)).astype(float)
    assert abs(ra.alpha(rand, "ordinal")) < 0.08


def test_noise_lowers_alpha_monotonically():
    rng = np.random.default_rng(2)
    base = rng.integers(0, 11, size=60).astype(float)
    a = []
    for sd in (0.5, 1.5, 3.0):
        d = np.clip(np.round(base + rng.normal(0, sd, size=(4, 60))), 0, 10)
        a.append(ra.alpha(d, "ordinal"))
    assert a[0] > a[1] > a[2]


def test_pair_gaps():
    d = np.array([[1, 5], [1, 7], [3, np.nan]], float)
    gap, w1 = ra.pair_gaps(d)
    # item0 pairs: 0,2,2 ; item1 pairs: 2 -> mean 6/4
    assert abs(gap - 1.5) < 1e-12 and abs(w1 - 0.25) < 1e-12


def test_recovers_injected_shift_and_null():
    rng = np.random.default_rng(3)
    base = rng.integers(2, 8, size=30).astype(float)
    q1 = np.clip(np.round(base + rng.normal(0, 0.7, (4, 30))), 0, 10)
    q2 = np.clip(np.round(base + 2 + rng.normal(0, 0.7, (4, 30))), 0, 10)
    r = ra.analyse(q1, q2, n_boot=300)
    m, lo, hi = r["mean_diff_q2_minus_q1"]
    assert lo > 1.2 and hi < 2.8
    assert r["wilcoxon_p_item_diff"] < 0.001
    q2n = np.clip(np.round(base + rng.normal(0, 0.7, (4, 30))), 0, 10)
    m, lo, hi = ra.analyse(q1, q2n, n_boot=300)["mean_diff_q2_minus_q1"]
    assert lo < 0 < hi
    # same construct: a rater's two answers differ about as much as two raters do
    assert 0.6 < ra.analyse(q1, q2n, n_boot=50)["cross_to_between_ratio"][0] < 1.5


def test_load_long(tmp_path):
    p = tmp_path / "a.csv"
    p.write_text("rater,item,gate,q1,q2\nR1,P01,state,days,weeks\nR2,P01,past,3,\nR1,P02,state,forever,forever\n")
    q1, q2, g, raters, items = ra.load_long(str(p))
    assert raters == ["R1", "R2"] and items == ["P01", "P02"]
    assert q1[0, 0] == 4 and q2[0, 0] == 5 and q1[1, 0] == 3 and np.isnan(q2[1, 0]) and np.isnan(q1[1, 1])
    assert g[0, 0] == 0 and g[1, 0] == 1
