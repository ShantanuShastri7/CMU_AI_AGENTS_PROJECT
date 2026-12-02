"""items.jsonl -> data/predictions/prompts_<version>.jsonl for the dev and test splits."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import prompt

root = os.path.join(os.path.dirname(__file__), "..")
items = [json.loads(l) for l in open(os.path.join(root, "data", "processed", "items.jsonl"))]
out = os.path.join(root, "data", "predictions", f"prompts_{prompt.VERSION}.jsonl")
n = 0
with open(out, "w") as f:
    for it in items:
        if it["split"] in ("dev", "test") and len(it["labels"]) >= 2:
            f.write(json.dumps({"id": it["id"], "prompt": prompt.render(it)}) + "\n")
            n += 1
print("prompts", n, "->", out)
