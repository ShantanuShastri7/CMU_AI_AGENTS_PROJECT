"""Per-kind end dates for the extracted LongMemEval-S facts (kind read by a model, lifetime per kind fitted on Memora dev).

Usage: .venv/bin/python -I -B scripts/lme_ours_kind.py --env-file <env file>
Reads results/lme_ours/hist_noend.jsonl. Renders each fact as "The user's <attribute>: <value>", asks the reader model which of
Memora's seven record types it is (the same prompt text as on Memora), and sets valid_to = session date + the type's lifetime
(none for types without a finite lifetime and for unparsed answers). The lifetimes are fitted on all five Memora dev personas.
Writes results/lme_ours/kinds.jsonl, hist_kind.jsonl, kind_summary.json and spend_kind.jsonl. Course credit.
"""
import argparse, datetime as dt, glob, json, math, os, sys
from concurrent.futures import ThreadPoolExecutor
from threading import local

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas.api import Cache, Client, content  # noqa: E402
from memory_canvas.config import load_config, load_env, resolve_model  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from vh import masked_eval as E, masked_models as MM  # noqa: E402

D = os.path.join(ROOT, "results", "lme_ours")
Q = "Statement: {s}\n\nWhich type of record is this statement about? Choose exactly one of: expense, steps, todo, calendar, document, preference, goal.\nAnswer with that single word only."


def statement(f):
    return f"The user's {f['attribute'].replace('_', ' ')}: {f['value']}"


def spent():
    return sum(json.loads(l)["usd"] for p in glob.glob(os.path.join(D, "spend*.jsonl")) for l in open(p) if l.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env-file", required=True)
    a = ap.parse_args()
    load_env(os.path.join(ROOT, a.env_file))
    cfg = load_config(os.path.join(D, "config_extract.toml"))
    st = dict(resolve_model(cfg, "reader")); st["max_tokens"] = 8
    hs = [json.loads(l) for l in open(os.path.join(D, "hist_noend.jsonl"))]
    stmts = sorted({statement(f) for h in hs for s in h["sessions"] for f in json.loads(s["text"])["facts"]})
    print(len(stmts), "unique statements", flush=True)
    tl, clients = local(), []

    def ask(s):
        if not hasattr(tl, "c"):
            tl.c = Client(Cache(os.path.join(D, f"cache_kind_{len(clients)}.sqlite")), TokenCounter(None), cfg.get("budget"))
            clients.append(tl.c)
        try:
            return s, content(tl.c.complete(st, [{"role": "user", "content": Q.format(s=s)}], role="reader"))
        except Exception as exc:
            return s, "ERR " + type(exc).__name__
    with ThreadPoolExecutor(16) as ex:
        got = dict(ex.map(ask, stmts))
    usd = sum(c.physical_usage.input_tokens * 0.07e-6 + c.physical_usage.output_tokens * 0.14e-6 for c in clients)
    with open(os.path.join(D, "spend_kind.jsonl"), "a") as fh:
        fh.write(json.dumps({"step": "kind", "calls": sum(c.physical_usage.calls for c in clients), "usd": round(usd, 5)}) + "\n")
    with open(os.path.join(D, "kinds.jsonl"), "w") as fh:
        for s, t in got.items():
            fh.write(json.dumps({"statement": s, "reply": t, "kind": MM.parse_kind(t)}) + "\n")
    recs = []
    for n in ("weekly", "monthly", "quarterly"):
        recs += [r for r in (json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", f"{n}.jsonl"))) if r["split"] == "dev"]
    taus = E.ByKey("kind").fit(E.group_pairs(recs), None).taus
    out = {"unique_statements": len(stmts), "spend_usd": round(usd, 4), "taus_days": {k: (None if math.isinf(v) else float(v)) for k, v in taus.items()},
           "kind_counts": {}, "facts": 0, "ended_before_question": 0}
    with open(os.path.join(D, "hist_kind.jsonl"), "w") as fh:
        for h in hs:
            qdate = h["questions"][0]["date"]
            for s in h["sessions"]:
                facts = json.loads(s["text"])["facts"]
                start = dt.datetime.fromisoformat(s["observed_at"])
                for f in facts:
                    k = MM.parse_kind(got[statement(f)])
                    out["kind_counts"][str(k)] = out["kind_counts"].get(str(k), 0) + 1
                    out["facts"] += 1
                    tau = taus.get(k, math.inf)
                    if not math.isinf(tau):
                        end = (start + dt.timedelta(days=max(float(tau), 1e-3))).isoformat()
                        f["valid_to"] = end
                        out["ended_before_question"] += end < qdate
                s["text"] = json.dumps({"facts": facts}, ensure_ascii=True)
            fh.write(json.dumps(h, ensure_ascii=True) + "\n")
    out["share_ended_before_question"] = round(out["ended_before_question"] / out["facts"], 3)
    json.dump(out, open(os.path.join(D, "kind_summary.json"), "w"), indent=1)
    print(json.dumps(out, indent=1), "total spend so far", round(spent(), 4))


if __name__ == "__main__":
    main()
