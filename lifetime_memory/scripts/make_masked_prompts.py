"""Write prompt files for model readouts on masked-update probes: DEV records only.

Usage: .venv/bin/python scripts/make_masked_prompts.py [--out data/masked] [--split dev|test]
Writes <out>/prompts_<split>_{readout,stays,readtime,kind}.jsonl ({"id","prompt"}; id = "<tag>::<record id>") and
<out>/prompts_<split>_probe.jsonl (the readout prompts under the UDS probe's id format "v2act::<record id>").
Only method inputs (statement, kind, dates) enter a prompt; no gold or evaluation field is read.
The split argument selects which personas' statements are written; the file name carries the split.
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import masked, masked_models as MM

ROOT = os.path.join(os.path.dirname(__file__), "..")
ap = argparse.ArgumentParser()
ap.add_argument("--out", default=os.path.join(ROOT, "data", "masked"))
ap.add_argument("--split", default="dev", choices=["dev", "test"])
a = ap.parse_args()
recs = []
for per in ("weekly", "monthly", "quarterly"):
    for l in open(os.path.join(a.out, per + ".jsonl")):
        r = json.loads(l)
        if r["split"] == a.split:
            recs.append(r)
assert recs and all(r["split"] == a.split for r in recs)
files = {"readout": MM.readout_prompt, "stays": MM.stays_prompt, "readtime": MM.readtime_prompt, "kind": MM.kind_prompt}
for tag, fn in files.items():
    with open(os.path.join(a.out, f"prompts_{a.split}_{tag}.jsonl"), "w") as f:
        for r in recs:
            f.write(json.dumps({"id": f"{tag}::{r['id']}", "prompt": fn(masked.method_input(r))}) + "\n")
with open(os.path.join(a.out, f"prompts_{a.split}_probe.jsonl"), "w") as f:
    for r in recs:
        f.write(json.dumps({"id": f"v2act::{r['id']}", "prompt": MM.readout_prompt(masked.method_input(r))}) + "\n")
print(len(recs), "dev probes")
