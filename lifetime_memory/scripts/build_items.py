"""Raw UDS-Time + EWT -> data/processed/items.jsonl (one labelled predicate per line)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import data_uds

out = os.path.join(os.path.dirname(__file__), "..", "data", "processed", "items.jsonl")
items = data_uds.load()
with open(out, "w") as f:
    for it in items:
        f.write(json.dumps(it) + "\n")
by = {}
for it in items:
    by[it["split"]] = by.get(it["split"], 0) + 1
print("items", len(items), by)
