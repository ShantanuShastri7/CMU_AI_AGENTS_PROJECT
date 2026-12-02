"""Blank rater sheets for the 30-item pilot (option Q5: same raters, same items, two questions).

Usage: .venv/bin/python scripts/make_rater_sheets.py [--raters 4]
Reads data/pilot/pilot30.jsonl. Writes data/pilot/sheets/R1.csv ... (one per rater, items in a
seeded per-rater order, question order alternating: odd raters answer q1 then q2, even raters q2 then q1),
data/pilot/sheets/template.csv (items in id order) and data/pilot/key.csv (source and licence per item, NOT for raters).
Sheets show the statement and, for UDS-Time items, the target word; never the source or any earlier label.
"""
import argparse, csv, json, os, random

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SEED = 1768


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raters", type=int, default=4)
    a = ap.parse_args()
    d = os.path.join(ROOT, "data", "pilot")
    items = [json.loads(l) for l in open(os.path.join(d, "pilot30.jsonl"))]
    items.sort(key=lambda c: c["pilot_id"])
    os.makedirs(os.path.join(d, "sheets"), exist_ok=True)
    with open(os.path.join(d, "key.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item", "cid", "source", "licence"])
        for c in items:
            w.writerow([c["pilot_id"], c["cid"], c["source"], c["licence"]])

    def write(path, order, q2_first):
        cols = ["item", "statement", "target_word", "gate"] + (["q2_reliable_until", "q1_situation_lasts"] if q2_first
                                                                else ["q1_situation_lasts", "q2_reliable_until"]) + ["note"]
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for c in order:
                row = {"item": c["pilot_id"], "statement": c["sentence"], "target_word": c["target"]}
                w.writerow([row.get(k, "") for k in cols])

    write(os.path.join(d, "sheets", "template.csv"), items, False)
    for r in range(1, a.raters + 1):
        order = items[:]
        random.Random(SEED * 100 + r).shuffle(order)
        write(os.path.join(d, "sheets", f"R{r}.csv"), order, r % 2 == 0)
    print(f"wrote {a.raters} sheets + template + key in {d}")


if __name__ == "__main__":
    main()
