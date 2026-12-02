"""Write a seeded subset of LongMemEval-S (cleaned) in the harness history format, for the lifetime pilot.

Usage: .venv/bin/python -I -B scripts/lme_pilot_export.py [--n-ku 40] [--per-other 4] [--seed 1768] [--calib 0]
Reads ~/work-data/11768/lme/longmemeval_s_cleaned.json (already downloaded). Uses the harness's own reader
(memory_canvas.data.longmemeval) from the read-only clone; no model call. Writes results/lme_pilot/lme_pilot.jsonl and
sample_ids.json (question ids by type). --calib N writes only N knowledge-update histories to lme_calib.jsonl.
"""
import argparse, json, os, random, sys

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas import data as D  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.expanduser("~/work-data/11768/lme/longmemeval_s_cleaned.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "lme_pilot"))
    ap.add_argument("--n-ku", type=int, default=40)
    ap.add_argument("--per-other", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1768)
    ap.add_argument("--calib", type=int, default=0)
    a = ap.parse_args()
    histories = D.longmemeval(json.load(open(a.src)))
    by = {}
    for h in histories:
        for q in h.questions:
            by.setdefault(q.category, []).append(q.id)
    rng = random.Random(a.seed)
    chosen = {}
    for cat in sorted(by):
        ids = sorted(by[cat])
        rng.shuffle(ids)
        chosen[cat] = sorted(ids[:(a.n_ku if cat == "knowledge-update" else a.per_other)])
    if a.calib:
        chosen = {"knowledge-update": sorted(by["knowledge-update"])[:0] or chosen["knowledge-update"][:a.calib]}
    keep = {i for ids in chosen.values() for i in ids}
    sub = D.select(histories, keep)
    name = "lme_calib.jsonl" if a.calib else "lme_pilot.jsonl"
    # The harness reader splits lines with str.splitlines(), which also breaks on U+2028 and similar characters that
    # json.dumps(ensure_ascii=False) leaves raw, so histories are written with ASCII escapes instead.
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, name), "w") as fh:
        for h in sub:
            fh.write(json.dumps(h.to_dict(), ensure_ascii=True) + "\n")
    if not a.calib:
        json.dump({"seed": a.seed, "question_ids": chosen}, open(os.path.join(a.out, "sample_ids.json"), "w"), indent=1)
    print({k: len(v) for k, v in chosen.items()}, "histories", len(sub))


if __name__ == "__main__":
    main()
