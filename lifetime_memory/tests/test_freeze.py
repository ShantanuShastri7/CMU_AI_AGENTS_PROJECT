"""Gates around the single test scoring. None of these scores the test split: evaluation is stubbed."""
import argparse, os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import pytest
import run_eval as R
import freeze_check as F

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def ns(**kw):
    d = dict(split="test", final=True, delay="", remention=None, with_construct=True, subset="", tag="")
    d.update(kw)
    return argparse.Namespace(**d)


def test_test_split_refused_without_final(tmp_path):
    called = []
    with pytest.raises(SystemExit):
        R.run_all(ns(final=False), results_dir=str(tmp_path), evaluate_fn=called.append)
    assert not called and not (tmp_path / "test_touch.log").exists()


def test_final_writes_exactly_one_log_line_for_both_scorings(tmp_path):
    seen = []
    R.run_all(ns(), results_dir=str(tmp_path), evaluate_fn=lambda a: seen.append((a.subset, a.tag)))
    assert seen == [("", ""), ("construct", "construct")]
    assert len((tmp_path / "test_touch.log").read_text().strip().splitlines()) == 1


def test_dev_run_never_writes_the_log(tmp_path):
    R.run_all(ns(split="dev", final=False), results_dir=str(tmp_path), evaluate_fn=lambda a: None)
    assert not (tmp_path / "test_touch.log").exists()


def test_window_parameter_reaches_the_stream_config():
    saved = dict(R.PRIMARY)
    try:
        R.run_all(ns(split="dev", final=False, delay="1h-1y"), evaluate_fn=lambda a: None)
        assert R.PRIMARY["delay_min"] == 3600.0 and abs(R.PRIMARY["delay_max"] - 365.25 * 86400) < 1
    finally:
        R.PRIMARY.clear(); R.PRIMARY.update(saved)


def test_manifest_detects_change_and_window(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "ROOT", str(tmp_path))
    os.makedirs(tmp_path / "vh")
    (tmp_path / "vh" / "a.py").write_text("x=1\n")
    for p in F.CODE:
        os.makedirs(os.path.dirname(tmp_path / p) or tmp_path, exist_ok=True)
        (tmp_path / p).write_text("c\n")
    m = str(tmp_path / "freeze" / "manifest.txt")
    F.write_manifest(m, [], "1h-1y")
    assert F.verify_manifest(m, "1h-1y") == []
    assert any("window differs" in p for p in F.verify_manifest(m, ""))
    (tmp_path / "vh" / "a.py").write_text("x=2\n")
    assert any("changed since the freeze: vh/a.py" in p for p in F.verify_manifest(m, "1h-1y"))
    os.makedirs(tmp_path / "results"); (tmp_path / "results" / "test_touch.log").write_text("x\n")
    assert any("already scored" in p for p in F.verify_manifest(m, "1h-1y"))


def test_reproduce_dry_run_one_test_command_with_window():
    r = subprocess.run(["bash", "reproduce.sh", "--dry-run", "--window", "1h-1y"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0 and "--delay 1h-1y" in r.stdout and "--split test" not in r.stdout


def test_reproduce_final_refuses_without_freeze_record():
    if os.path.exists(os.path.join(ROOT, "docs/freeze/manifest.txt")):
        pytest.skip("a freeze record exists")
    r = subprocess.run(["bash", "reproduce.sh", "--dry-run", "--final"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 3 and "Refusing --final" in r.stderr and "--split test" not in r.stdout
    assert not os.path.exists(os.path.join(ROOT, "results/test_touch.log"))


def test_named_secondary_window_is_scored_in_the_same_touch(tmp_path):
    saved = dict(R.PRIMARY)
    seen = []
    try:
        R.run_all(ns(delay="1m-10y", also_window="1h-1y"), results_dir=str(tmp_path),
                  evaluate_fn=lambda a: seen.append((a.subset, a.tag, R.PRIMARY["delay_min"], R.PRIMARY["delay_max"])))
    finally:
        R.PRIMARY.clear(); R.PRIMARY.update(saved)
    assert seen[0][:2] == ("", "") and seen[1][:2] == ("construct", "construct")
    assert seen[0][2:] == seen[1][2:]                       # main window for both main scorings
    assert seen[2][:2] == ("", "delay1h1y") and seen[2][2:] == (3600.0, 365.25 * 86400.0)
    assert len((tmp_path / "test_touch.log").read_text().strip().splitlines()) == 1
