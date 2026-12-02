"""Write the 44 reviewed knowledge-update histories (full, original question) in the harness history format.

Usage: .venv/bin/python -I -B scripts/transfer_export.py
Reads ~/work-data/11768/lme/longmemeval_s_cleaned.json (our copy; same hash as the teammate's) and the 44 kept probe ids from
the teammate repo's review file (read-only, via git show). Writes results/transfer/cbt_hist.jsonl. No model call.
"""
import csv, io, json, os, subprocess, sys

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas import data as D  # noqa: E402

REPO = os.path.expanduser("~/work-data/11768/teammate-repo")
out = os.path.join(ROOT, "results", "transfer")
rows = subprocess.run(["git", "-C", REPO, "show", "origin/sanath/confirm-before-trust:data/cbt/silent_expiration/review.csv"], check=True, capture_output=True, text=True).stdout
keep = {r["probe_id"] for r in csv.DictReader(io.StringIO(rows)) if r["keep"].strip().lower() == "yes"}
hs = D.select(D.longmemeval(json.load(open(os.path.expanduser("~/work-data/11768/lme/longmemeval_s_cleaned.json")))), keep)
assert len(hs) == 44, len(hs)
os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "cbt_hist.jsonl"), "w") as fh:
    for h in hs:
        fh.write(json.dumps(h.to_dict(), ensure_ascii=True) + "\n")
print(len(hs), "histories")
