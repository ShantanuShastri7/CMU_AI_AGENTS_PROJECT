"""Run D predictions: the report owner's C1, C2, C3 on his frozen LongMemEval test selection, with and without our predicted end date.

Usage: OPENAI_MODEL=deepseek/deepseek-v4-flash-0731 .venv/bin/python -I -B scripts/run_d_predict.py predict --env-file <env>
Variants (declared before the run in LIFETIME_MEMORY_TEAM_HANDOFF.md): none (replay of his base, driver check), set (primary: end date on
set facts only), setadd (sensitivity: set and add facts). Facts come from his saved stores, loaded explicitly; the saved query plans are reused;
source-stated valid_to values are never overwritten. Output roots: results/run_d/<variant>/test-lme (new roots; his run folder is not touched).
"""
import argparse, concurrent.futures as cf, datetime as dt, json, math, os, shutil, sys, collections

import numpy as np

sys.dont_write_bytecode = True
FINAL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # repo root (holds memory_canvas, configs, data, runs)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, FINAL); sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "scripts"))
from memory_canvas.api import Cache, Client  # noqa: E402
from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.data import load_histories, select  # noqa: E402
from memory_canvas.memory import FactCanvas  # noqa: E402
from memory_canvas.metrics import lexical  # noqa: E402
from memory_canvas.reader import answer  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from memory_canvas.types import QueryPlan, digest  # noqa: E402
from vh import buckets, predictors  # noqa: E402
import run_d_adapter as AD  # noqa: E402

OUT = os.path.join(ROOT, "results", "run_d")
VARIANTS = {"none": (), "none2": (), "set": ("set",), "setadd": ("set", "add")}
SHIFT, CAP, DAY = 3.75, 300, 86400.0
CONDS = ["C1", "C2", "C3"]


def lifetime_table():
    items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
    return predictors.lexical_table([it for it in items if it["split"] == "train"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["predict"])
    ap.add_argument("--env-file", required=True)
    ap.add_argument("--variants", default="none,set,setadd")
    a = ap.parse_args()
    load_env(a.env_file)
    config = load_config(os.path.join(FINAL, "configs/research_all.toml"))
    exp = config["experiment"]
    from memory_canvas.config import resolve_model
    heads = json.load(open(os.path.join(OUT, "headverbs.json")))
    table, glob_b = lifetime_table()
    default_days = buckets.point(glob_b) / DAY * math.exp(SHIFT)
    hists = load_histories(os.path.join(FINAL, "data/prepared/lme-s.jsonl"))
    sel = json.load(open(os.path.join(FINAL, "data/prepared/selections/lme-test.json")))
    hists = select(hists, ids=set(sel["question_ids"]))
    base_manifest = json.load(open(os.path.join(FINAL, "runs/research-sail-v7/test-lme/manifest.json")))
    base_rows = [json.loads(l) for l in open(os.path.join(FINAL, "runs/research-sail-v7/test-lme/results.jsonl")) if l.strip()]
    plans = {r["question_id"]: r["plan"] for r in base_rows if r["condition"] == "C2"}
    counter = TokenCounter(exp.get("tokenizer"), exp.get("tokenizer_local_only", True))
    cov = collections.OrderedDict()

    def tau_for(f):
        lemma = heads.get(f.quote[:CAP])
        inb = lemma in table if lemma else False
        b = table[lemma] if inb else glob_b
        cov_acc["n"] += 1; cov_acc["in_table"] += inb; cov_acc["unreadable"] += lemma is None
        t = buckets.point(b) / DAY * math.exp(SHIFT)
        cov_acc["taus"].append(t)
        return t

    for v in a.variants.split(","):
        run_dir = os.path.join(OUT, v, "test-lme")
        os.makedirs(run_dir, exist_ok=True)
        manifest = dict(base_manifest)
        manifest["run_d_variant"] = {"variant": v, "ops": list(VARIANTS[v]), "provenance": AD.PROVENANCE, "shift": SHIFT,
                                     "note": "Reader outputs of our adapter on his saved stores; his run folder is untouched."}
        json.dump(manifest, open(os.path.join(run_dir, "manifest.json"), "w"), indent=2)
        res_path = os.path.join(run_dir, "results.jsonl")
        open(res_path, "w").close()
        client = Client(Cache(os.path.join(OUT, "reader_cache2.sqlite" if v == "none2" else "reader_cache.sqlite")), counter, {"max_api_attempts": 100000, "max_reserved_tokens": 100000000})
        cov_acc = {"n": 0, "in_table": 0, "unreadable": 0, "never": 0, "taus": []}
        jobs = []
        changed_total = 0
        for h in hists:
            facts, _ = AD.load_store(os.path.join(FINAL, "runs/research-sail-v7/test-lme/stores", digest(h.id)[:24] + ".json"))
            facts2, changes = AD.overlay(facts, tau_for, ops=VARIANTS[v]) if VARIANTS[v] else (facts, {})
            changed_total += len(changes)
            cov_acc["never"] += len(getattr(AD.overlay, "never", [])) if VARIANTS[v] else 0
            store = FactCanvas(h, facts2, counter, int(exp.get("memory_tokens", 2048)), int(exp.get("top_k", 8)), int(exp.get("raw_chunk_chars", 4000)))
            for q in h.questions:
                for c in CONDS:
                    jobs.append((h, q, c, store))

        def one(job):
            h, q, c, store = job
            row = {"question_id": q.id, "history_id": h.id, "benchmark": h.benchmark, "category": q.category, "condition": c,
                   "replicate": 0, "metric": q.metric, "variant": v}
            try:
                plan = QueryPlan(**{k: plans[q.id][k] for k in ("mode", "as_of", "terms")})
                pred, usage, views, tc, fin = answer(q, plan, store, c, config, client, 0)
                row.update(status="ok", prediction=pred, finish_reason=fin, lexical=lexical(pred, q.answers), score=None,
                           plan=plan.__dict__, reader_usage=usage.__dict__, memory=[x.audit() for x in views])
            except Exception as exc:
                row.update(status="error", error=type(exc).__name__ + ": " + str(exc), score=None)
            return row

        with cf.ThreadPoolExecutor(8) as ex:
            rows = list(ex.map(one, jobs))
        with open(res_path, "w") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        taus = np.array(cov_acc["taus"]) if cov_acc["taus"] else np.array([0.0])
        cov[v] = {"facts_given_end_date": changed_total, "ok": sum(r["status"] == "ok" for r in rows), "errors": sum(r["status"] != "ok" for r in rows),
                  "reads": cov_acc["n"], "lemma_in_table": cov_acc["in_table"], "unreadable_reply": cov_acc["unreadable"], "lifetime_past_year_9999_no_end": cov_acc["never"],
                  "tau_days_quantiles_5_25_50_75_95": [round(float(x), 2) for x in np.percentile(taus, [5, 25, 50, 75, 95])],
                  "default_days": round(default_days, 2), "usage": client.physical_usage.__dict__}
        print(v, json.dumps(cov[v]), flush=True)
        client.cache.db.close()
    cp = os.path.join(OUT, "coverage.json"); old = json.load(open(cp)) if os.path.exists(cp) else {}
    old.update(cov); json.dump(old, open(cp, "w"), indent=1)


if __name__ == "__main__":
    main()
