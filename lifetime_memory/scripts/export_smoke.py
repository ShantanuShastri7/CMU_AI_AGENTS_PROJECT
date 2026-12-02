"""Real-model smoke test: harness C0-C3 memory, hidden update, ten masked/control probes (weekly dev).

Usage: .venv/bin/python -I -B scripts/export_smoke.py [--cap 0.05] [--dry-run]
Reads results/export_demo/demo_hidden.jsonl (made by scripts/export_demo.py). Memory text comes from the harness's
FactCanvas (read-only import); the reader prompt and message layout are the harness's inject mode. The endpoint and key
come from scripts/api_predict.py's configuration; the key is never printed. Yes/no scoring is ours: the first word
of the reply must be yes or no. Writes results/export_demo/smoke_{replies.jsonl,results.md}.
"""
import argparse, json, os, re, sys

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
import api_predict as ap  # noqa: E402
from memory_canvas.data import load_histories  # noqa: E402
from memory_canvas.extract import extract, plan  # noqa: E402
from memory_canvas.memory import FactCanvas  # noqa: E402
from memory_canvas.reader import READER_PROMPT  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from dataclasses import asdict  # noqa: E402

PRICE_IN, PRICE_OUT = 0.07, 0.14
OUT = os.path.join(ROOT, "results", "export_demo")


def score(text, gold):
    w = re.findall(r"[a-z]+", text.lower())
    pred = w[0] if w and w[0] in ("yes", "no") else None
    return pred, pred == gold


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--cap", type=float, default=0.05)
    a.add_argument("--dry-run", action="store_true")
    a = a.parse_args()
    counter = TokenCounter()
    cfg0 = {"experiment": {"extraction": "structured"}}
    jobs = []
    for h in load_histories(os.path.join(OUT, "demo_hidden.jsonl")):
        facts, _ = extract(h, cfg0, None)
        store = FactCanvas(h, facts, counter, 2048, 8, 4000)
        q = h.questions[0]
        qp, _ = plan(q, cfg0, None)
        for c in ["C0", "C1", "C2", "C3"]:
            v = store.retrieve(qp.terms or q.text, qp, c, q.date)
            msg = [{"role": "system", "content": READER_PROMPT},
                   {"role": "user", "content": json.dumps({"question": q.text, "question_date": q.date,
                                                           "query_plan": asdict(qp), "memory": v.text}, ensure_ascii=False)}]
            jobs.append({"id": q.id, "cond": c, "gold": q.answers[0], "cls": q.category, "msg": msg})
    est_in = sum(counter.messages(j["msg"]) for j in jobs)
    est_out = 256 * len(jobs)  # harness max_tokens, worst case
    est = est_in / 1e6 * PRICE_IN + est_out / 1e6 * PRICE_OUT
    print(f"calls {len(jobs)}, est in {est_in}, worst-case out {est_out}, est ${est:.4f} (cap ${a.cap})")
    if a.dry_run:
        return
    if est > a.cap:
        sys.exit("estimate over cap: aborting")
    missing, c = ap.cfg()
    if missing:
        sys.exit("missing variables: " + ", ".join(missing))
    spent_in = spent_out = 0
    rows = []
    for j in jobs:
        body = {"model": c["model"], "messages": j["msg"], "temperature": 0, "max_tokens": 256,
                "metadata": {"completion_window": "asap"}, "reasoning_effort": "none"}
        resp = ap.request(c, "/chat/completions", body)
        text = (resp["choices"][0].get("message") or {}).get("content") or ""
        u = resp.get("usage") or {}
        spent_in += u.get("prompt_tokens", 0)
        spent_out += u.get("completion_tokens", 0)
        pred, ok = score(text, j["gold"])
        rows.append({"id": j["id"], "cond": j["cond"], "cls": j["cls"], "gold": j["gold"], "pred": pred, "ok": ok, "text": text[:200]})
        if spent_in / 1e6 * PRICE_IN + spent_out / 1e6 * PRICE_OUT > a.cap:
            print("cap reached, stopping")
            break
    with open(os.path.join(OUT, "smoke_replies.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    L = ["# Smoke test: harness C0-C3, update hidden, DeepSeek V4 Flash", "", "| condition | masked correct (of 5) | control correct (of 5) | no/unparsed replies |", "|---|---|---|---|"]
    for cd in ["C0", "C1", "C2", "C3"]:
        m = sum(r["ok"] for r in rows if r["cond"] == cd and r["cls"] == "masked")
        k = sum(r["ok"] for r in rows if r["cond"] == cd and r["cls"] == "control")
        bad = sum(r["pred"] is None for r in rows if r["cond"] == cd)
        L.append(f"| {cd} | {m} | {k} | {bad} unparsed |")
    cost = spent_in / 1e6 * PRICE_IN + spent_out / 1e6 * PRICE_OUT
    L += ["", f"Spend: ${cost:.4f} ({spent_in:,} in / {spent_out:,} out tokens, {len(rows)} calls, model {c['model']}); estimate ${est:.4f}."]
    open(os.path.join(OUT, "smoke_results.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
