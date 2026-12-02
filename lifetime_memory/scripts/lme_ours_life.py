"""Write the extracted LongMemEval-S fact lists with and without a predicted end date on every fact.

Usage: .venv/bin/python -I -B scripts/lme_ours_life.py
Reads results/lme_ours/extract/shard_*.jsonl and the Memora dev pairs (for the one shift) and the UDS-Time train items (for
the head-verb table). No model call. Writes results/lme_ours/hist_noend.jsonl and hist_wp.jsonl.
End date of a fact = session date + lifetime(head verb) x exp(shift). The table is the UDS-Time word prior; the single
shift is fitted on all five Memora dev personas and reused unchanged here (nothing is tuned on LongMemEval-S).
An unknown or missing head verb takes the table's global median bucket.
"""
import datetime as dt, glob, json, math, os, sys

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import buckets, masked_eval as E, predictors  # noqa: E402

D = os.path.join(ROOT, "results", "lme_ours")


def main():
    recs = []
    for n in ("weekly", "monthly", "quarterly"):
        recs += [r for r in (json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", f"{n}.jsonl"))) if r["split"] == "dev"]
    items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
    table, glob_b = predictors.lexical_table([it for it in items if it["split"] == "train"])
    shift = E.WordPrior(table, glob_b).fit(E.group_pairs(recs), None).shift
    order = [json.loads(l)["id"] for l in open(os.path.join(D, "lme_pilot.jsonl"))]
    by = {}
    for p in glob.glob(os.path.join(D, "extract", "shard_*.jsonl")):
        for l in open(p):
            h = json.loads(l)
            by[h["id"]] = h
    hs = [by[i] for i in order if i in by]
    stats = {"histories": len(hs), "facts": 0, "ended_before_question": 0, "head_in_table": 0, "shift": shift}
    with open(os.path.join(D, "hist_noend.jsonl"), "w") as f0, open(os.path.join(D, "hist_wp.jsonl"), "w") as f1:
        for h in hs:
            qdate = h["questions"][0]["date"]
            h_wp = json.loads(json.dumps(h))
            for s, s_wp in zip(h["sessions"], h_wp["sessions"]):
                facts = json.loads(s["text"])["facts"]
                for f in facts:
                    f.pop("head", None) if False else None
                wp = json.loads(s_wp["text"])["facts"]
                start = dt.datetime.fromisoformat(s["observed_at"])
                for f in wp:
                    b = table.get(f.get("head", ""))
                    stats["head_in_table"] += b is not None
                    b = glob_b if b is None else b
                    tau = buckets.point(b) / buckets.DAY * math.exp(shift)
                    if tau is not None and not math.isinf(tau):
                        end = start + dt.timedelta(days=max(tau, 1e-3))
                        f["valid_to"] = end.isoformat()
                        stats["ended_before_question"] += end.isoformat() < qdate
                    stats["facts"] += 1
                s_wp["text"] = json.dumps({"facts": wp}, ensure_ascii=True)
            f0.write(json.dumps(h, ensure_ascii=True) + "\n")
            f1.write(json.dumps(h_wp, ensure_ascii=True) + "\n")
    stats["share_ended_before_question"] = round(stats["ended_before_question"] / max(stats["facts"], 1), 3)
    json.dump(stats, open(os.path.join(D, "life_summary.json"), "w"), indent=1)
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
