import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import tokens


def test_stores_keep_sentences_whole_and_cover_all():
    groups = np.repeat(np.arange(40), 3)
    st = tokens.make_stores(groups, 10, seed=1)
    allidx = np.concatenate(st)
    assert sorted(allidx.tolist()) == list(range(120))
    for s in st:
        assert len(s) >= 10
        for g in set(groups[s]):
            assert set(np.flatnonzero(groups == g)) <= set(s.tolist())


def test_threshold_and_topk():
    kept = np.array([[1, 1], [1, 0], [1, 1], [0, 1]], dtype=bool)
    age = np.array([[5., 1.], [1., 9.], [3., 2.], [0., 3.]])
    ln = np.array([10, 20, 30, 40])
    assert tokens.snapshot_tokens(kept, age, ln).tolist() == [60.0, 80.0]
    # k=2: col0 trusted ages (5,1,3) -> items 1,2 ; col1 trusted ages (1,2,3) -> items 0,2
    assert tokens.snapshot_tokens(kept, age, ln, k=2).tolist() == [50.0, 40.0]
    # k above the number kept equals threshold
    assert tokens.snapshot_tokens(kept, age, ln, k=10).tolist() == [60.0, 80.0]


def test_equal_accuracy_picks_cheapest_within_margin():
    # 3 parameters, 1 unit. counts tp,fn,tn,fp
    counts = np.array([[[9, 1, 9, 1]], [[8, 2, 8, 2]], [[5, 5, 5, 5]]], dtype=float)
    tok = np.array([[100.], [60.], [10.]])
    W = np.ones((1, 1))
    ns = np.array([1.0])
    assert tokens.equal_accuracy(counts, tok, ns, W, 0, 0.0)[0] == 100.0
    assert tokens.equal_accuracy(counts, tok, ns, W, 0, 0.11)[0] == 60.0
    assert tokens.equal_accuracy(counts, tok, ns, W, 0, 0.5)[0] == 10.0
