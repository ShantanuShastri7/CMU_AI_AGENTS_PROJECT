"""Merge dev and test replies for the act wording into one file per model, ids without the variant prefix.

Writes data/predictions/<model>_act.jsonl for each model whose dev and test files both exist.
"""
import json, os

ROOT = os.path.join(os.path.dirname(__file__), "..")
P = os.path.join(ROOT, "data", "predictions")
MODELS = {  # name: (dev file, test file)
    "qwen3_8b": ("qwen3_8b_v2_dev.jsonl", "qwen3_8b_v2act_test.jsonl"),
    "qwen3_32b": ("qwen3_32b_v2_dev_modal.jsonl", "qwen3_32b_v2act_test.jsonl"),
    "sail_dsv4flash": ("sail_dsv4flash_v2_dev.jsonl", "sail_dsv4flash_v2act_test.jsonl"),
    "qwen3_8b_probe": ("qwen3_8b_probe_v2act_dev.jsonl", "qwen3_8b_probe_v2act_test.jsonl"),  # linear probe, 19 Nov
}
PREFIX = "v2act::"

for name, (dev, test) in MODELS.items():
    paths = [os.path.join(P, dev), os.path.join(P, test)]
    if not all(os.path.exists(p) for p in paths):
        print("skipped", name, "(missing:", [os.path.basename(p) for p in paths if not os.path.exists(p)], ")")
        continue
    rows = {}
    for p in paths:
        for line in open(p):
            r = json.loads(line)
            if r["id"].startswith(PREFIX):
                r["id"] = r["id"][len(PREFIX):]
                rows[r["id"]] = r
    out = os.path.join(P, name + "_act.jsonl")
    with open(out, "w") as f:
        for r in rows.values():
            f.write(json.dumps(r) + "\n")
    print("wrote", len(rows), out)
