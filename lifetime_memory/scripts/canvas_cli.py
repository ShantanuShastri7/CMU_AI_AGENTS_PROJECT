"""Run the shared harness's CLI from this repo without touching its clone.

Usage: .venv/bin/python -I -B scripts/canvas_cli.py <harness arguments>
Puts the read-only clone first on sys.path, then calls memory_canvas.__main__.main. Relative paths resolve
against the current directory, so run it from the repo root; the harness writes only where --run-dir and
--cache point (results/canvas_dev/).
"""
import os, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
