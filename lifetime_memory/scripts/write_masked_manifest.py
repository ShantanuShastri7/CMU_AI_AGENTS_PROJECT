"""Write docs/freeze/manifest.txt for the masked-update measurement (the freeze). Run once, at the freeze.

Usage: .venv/bin/python scripts/write_masked_manifest.py [--out docs/freeze/manifest.txt]
Hashes the code, data/masked files (probes, prompts, dev and test replies), probe replies when present, the
word-prior items file, and records the split rule, seed, gap bands, personas and row names.
Refuses to overwrite an existing manifest and refuses if results/masked/test_touch.log exists.
"""
import argparse, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import masked_freeze

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(ROOT, "docs", "freeze", "manifest.txt"))
a = ap.parse_args()
if os.path.exists(a.out):
    sys.exit(f"refused: {a.out} exists")
if os.path.exists(os.path.join(ROOT, "results", "masked", "test_touch.log")):
    sys.exit("refused: test was already scored")
n = masked_freeze.write_manifest(ROOT, a.out)
print(f"wrote {a.out} ({n} lines)")
