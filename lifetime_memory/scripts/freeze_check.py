"""Readiness checks before `./reproduce.sh --final`, and the freeze record. Never runs --final, never scores test.

Usage:
  .venv/bin/python scripts/freeze_check.py                       # readiness checks
  .venv/bin/python scripts/freeze_check.py --manifest docs/freeze/manifest.txt [--window 1h-1y]   # record the freeze
  .venv/bin/python scripts/freeze_check.py --verify docs/freeze/manifest.txt [--window 1h-1y]     # used by reproduce.sh --final
Checks: no test_touch.log; tests pass; raw data and items present; every LLM file covers every test id;
the test split is refused without --final. The manifest hashes only what decides the test numbers
(vh/*.py, run_eval, build_items, make_prompts, reproduce.sh, items.jsonl, the LLM files) plus the window.
Exit code 1 if any check fails.
"""
import argparse, hashlib, os, subprocess, sys, json

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DEFAULT_LLMS = ["data/predictions/qwen3_8b_act.jsonl", "data/predictions/qwen3_32b_act.jsonl",
                "data/predictions/sail_dsv4flash_act.jsonl"]  # main wording = act (decision D, 2026-11-19)
CODE = ["scripts/run_eval.py", "scripts/build_items.py", "scripts/make_prompts.py", "scripts/make_prompts_v2.py", "reproduce.sh",
        "data/processed/items.jsonl"]


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()[:16]


def frozen_files(llms):
    vh = sorted(f"vh/{f}" for f in os.listdir(os.path.join(ROOT, "vh")) if f.endswith(".py"))
    return vh + CODE + list(llms)


def write_manifest(path, llms, window, also=""):
    lines = [f"# window={window or 'default'}", f"# also_window={also or 'none'}", "# llms=" + ",".join(llms)]
    lines += [f"{sha(p)}  {p}" for p in frozen_files(llms) if os.path.exists(os.path.join(ROOT, p))]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    open(path, "w").write("\n".join(lines) + "\n")
    return len(lines) - 3


def verify_manifest(path, window, also=""):
    """Return a list of problems (empty = the frozen state is intact)."""
    problems, listed = [], 0
    for line in open(path):
        line = line.rstrip("\n")
        if line.startswith("# window="):
            if line.split("=", 1)[1] != (window or "default"):
                problems.append(f"window differs: frozen {line.split('=',1)[1]}, now {window or 'default'}")
        elif line.startswith("# also_window="):
            if line.split("=", 1)[1] != (also or "none"):
                problems.append(f"secondary window differs: frozen {line.split('=',1)[1]}, now {also or 'none'}")
        elif line.startswith("#") or not line.strip():
            continue
        else:
            h, p = line.split("  ", 1)
            listed += 1
            if not os.path.exists(os.path.join(ROOT, p)):
                problems.append(f"missing: {p}")
            elif sha(p) != h:
                problems.append(f"changed since the freeze: {p}")
    if listed == 0:
        problems.append("manifest lists no files")
    if os.path.exists(os.path.join(ROOT, "results/test_touch.log")):
        problems.append("results/test_touch.log already exists: test was already scored")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="append", default=[])
    ap.add_argument("--manifest", default="")
    ap.add_argument("--verify", default="")
    ap.add_argument("--window", default="")
    ap.add_argument("--also-window", default="")
    a = ap.parse_args()
    llms = [s.split("=", 1)[-1] for s in a.llm] or DEFAULT_LLMS
    if a.verify:
        probs = verify_manifest(a.verify, a.window, a.also_window)
        for p in probs:
            print("FAIL " + p)
        print("freeze intact" if not probs else f"{len(probs)} problem(s)")
        sys.exit(1 if probs else 0)
    rows, py = [], os.path.join(ROOT, ".venv/bin/python")

    def check(name, ok, detail=""):
        rows.append((name, ok, detail))

    check("test never scored (no results/test_touch.log)", not os.path.exists(os.path.join(ROOT, "results/test_touch.log")))
    r = subprocess.run([py, "-m", "pytest", "-q", "tests"], cwd=ROOT, capture_output=True, text=True)
    check("tests pass", r.returncode == 0, r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:])
    for p in ("data/raw/uds_time/time.json", "data/raw/uds_time/genericity.json", "data/processed/items.jsonl"):
        check(f"present: {p}", os.path.exists(os.path.join(ROOT, p)))
    items = [json.loads(l) for l in open(os.path.join(ROOT, "data/processed/items.jsonl"))]
    test_ids = {i["id"] for i in items if i["split"] == "test" and len(i["labels"]) >= 2}
    for p in llms:
        full = os.path.join(ROOT, p)
        if not os.path.exists(full):
            check(f"LLM file {p}", False, "missing")
            continue
        have = {json.loads(l)["id"] for l in open(full)}
        miss = len(test_ids - have)
        check(f"LLM file covers all {len(test_ids)} test ids: {p}", miss == 0, f"{miss} missing")
    r = subprocess.run([py, "scripts/run_eval.py", "--split", "test"], cwd=ROOT, capture_output=True, text=True)
    check("run_eval refuses test without --final", r.returncode != 0 and "Refusing" in (r.stderr + r.stdout)
          and not os.path.exists(os.path.join(ROOT, "results/test_touch.log")))
    if a.manifest:
        n = write_manifest(a.manifest, llms, a.window, a.also_window)
        check(f"freeze manifest written ({n} files, window {a.window or 'default'})", True, a.manifest)
    for n, ok, d in rows:
        print(("PASS " if ok else "FAIL ") + n + (f"  ({d})" if d else ""))
    sys.exit(0 if all(ok for _, ok, _ in rows) else 1)


if __name__ == "__main__":
    main()
