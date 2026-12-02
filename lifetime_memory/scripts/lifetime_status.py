"""Write per-fact end dates (a predicted lifetime) into the structured Memora dev fact lists.

Usage: .venv/bin/python -I -B scripts/lifetime_status.py
Reads data/export_structured/*.jsonl and results/canvas_dev/shards/canvas_q*.jsonl (dev only), the cached model
replies in data/masked/replies/kind.jsonl, and the UDS-Time train items for the word prior. Calls no model.
Writes results/canvas_dev/life/<source>/<name>.jsonl, where the fact asked about carries valid_to = add date + lifetime.
Sources: kind_model (per-kind lifetime, kind read by a model), word_prior, oracle (real replacement date, ceiling).
kind_model and word_prior are fitted on four personas and applied to the fifth, rotating over all five dev personas.
"""
import datetime as dt
import json
import math
import os
import sys

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import masked_eval as E, masked_models as MM, predictors  # noqa: E402

PERIODS = ["weekly", "monthly", "quarterly"]
OUT = os.path.join(ROOT, "results", "canvas_dev", "life")
INPUTS = {
    "weekly": os.path.join(ROOT, "data", "export_structured", "memora_weekly_dev.jsonl"),
    "monthly": os.path.join(ROOT, "data", "export_structured", "memora_monthly_dev.jsonl"),
    **{f"q{i}": os.path.join(ROOT, "results", "canvas_dev", "shards", f"canvas_q{i}.jsonl") for i in range(4)},
}


def load_dev():
    recs = []
    for n in PERIODS:
        for line in open(os.path.join(ROOT, "data", "masked", f"{n}.jsonl")):
            r = json.loads(line)
            if r["split"] == "dev":
                recs.append(r)
    return recs


def end_date(add_date, tau_days):
    """ISO end date for a lifetime in days (None for no end)."""
    if tau_days is None or math.isinf(tau_days):
        return None
    start = dt.datetime.fromisoformat(add_date)
    return (start + dt.timedelta(days=max(float(tau_days), 0.0))).isoformat()


def held_out_taus(recs, make_fitted):
    """record id -> lifetime in days, fitted on the other four personas."""
    pairs = E.group_pairs(recs)
    out = {}
    for persona in sorted({m["persona"] for m, _ in pairs}):
        train = [p for p in pairs if p[0]["persona"] != persona]
        fitted = make_fitted(train)
        for m, c in (p for p in pairs if p[0]["persona"] == persona):
            for rec in (m, c):
                out[rec["id"]] = fitted(rec)
    return out


def main():
    recs = load_dev()
    items = [json.loads(line) for line in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
    table, glob = predictors.lexical_table([it for it in items if it["split"] == "train"])
    kind_by_id = {}
    for line in open(os.path.join(ROOT, "data", "masked", "replies", "kind.jsonl")):
        row = json.loads(line)
        kind_by_id[row["id"].split("::", 1)[1]] = MM.parse_kind(row["text"])
    ids = {r["id"] for r in recs}
    unparsed = sum(kind_by_id.get(i) is None for i in ids)

    def kind_model(train):
        f = E.KindInferred(kind_by_id).fit(train, None)
        return lambda rec: f.tau_for(rec["id"])

    def word_prior(train):
        f = E.WordPrior(table, glob).fit(train, None)
        return lambda rec: f.tau_days(rec["input"])

    taus = {"kind_model": held_out_taus(recs, kind_model), "word_prior": held_out_taus(recs, word_prior)}
    ends = {name: {i: end_date(r["input"]["add_date"], t[i]) for r in recs for i in [r["id"]]}
            for name, t in taus.items()}
    # Ceiling: the real replacement date for masked facts, no end for controls (reads gold).
    ends["oracle"] = {r["id"]: r["gold"]["replace_date"] for r in recs}
    statement = {r["id"]: r["input"]["statement"] for r in recs}
    summary = {"records": len(recs), "kind_unparsed": unparsed}
    for source, by_id in ends.items():
        n_end = sum(v is not None for v in by_id.values())
        summary[source] = {"facts_with_end_date": n_end, "facts_without": len(by_id) - n_end}
        os.makedirs(os.path.join(OUT, source), exist_ok=True)
        for name, path in INPUTS.items():
            written = 0
            with open(os.path.join(OUT, source, f"{name}.jsonl"), "w") as fh:
                for line in open(path):
                    history = json.loads(line)
                    sessions = {s["id"]: s for s in history["sessions"]}
                    for q in history["questions"]:
                        end = by_id.get(q["id"])
                        if end is None:
                            continue
                        session = sessions[q["evidence_ids"][0]]
                        facts = json.loads(session["text"])["facts"]
                        hit = [f for f in facts if f["operation"] == "add" and f["value"] == statement[q["id"]]]
                        if len(hit) != 1:
                            raise SystemExit(f"{q['id']}: expected one add fact, found {len(hit)}")
                        hit[0]["valid_to"] = end
                        session["text"] = json.dumps({"facts": facts}, ensure_ascii=False)
                        written += 1
                    fh.write(json.dumps(history, ensure_ascii=False) + "\n")
            summary[source][name] = written
    json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
