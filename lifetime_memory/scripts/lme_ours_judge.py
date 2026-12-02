"""Judge the LongMemEval-S answers with our own per-type yes/no prompts and write the table.

Usage: .venv/bin/python -I -B scripts/lme_ours_judge.py --env-file .env
Reads results/lme_ours/run_noend/results.jsonl (C0, C3), run_wp (C3 with word-prior end dates) and run_kind (C3 with per-kind end dates), the references
in results/lme_ours/lme_pilot.jsonl, and calls the judge model (DeepSeek V4 Flash, reasoning off) once per answer.
The prompts follow the per-type rules of the benchmark's published judge in our own words; this is NOT the official judge
file. Writes results/lme_ours/lme_ours.md, lme_ours.json and judgments.jsonl (cached). Course credit; cost is logged to spend_judge.jsonl.
"""
import argparse, json, os, random, sys
from collections import defaultdict

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas.api import Cache, Client, content  # noqa: E402
from memory_canvas.config import load_config, load_env, resolve_model  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402

D = os.path.join(ROOT, "results", "lme_ours")
BASE = ("I will give you a question, a correct answer, and a response from a model. Answer yes if the response contains the "
        "correct answer, or is equivalent to it, or gives all the intermediate steps that lead to it. Answer no otherwise. "
        "If the response gives only part of the information the answer needs, answer no.")
RULE = {
    "temporal-reasoning": " Do not penalise off-by-one errors in a count of days, weeks or months (for example 19 days when the answer is 18 is still correct).",
    "knowledge-update": " If the response mentions earlier information next to the updated answer, it is correct as long as the updated answer is the required answer.",
    "single-session-preference": " The response need not cover every point in the rubric. It is correct as long as it recalls and uses the user's personal information correctly.",
}
ABS = ("I will give you an unanswerable question, an explanation, and a response from a model. Answer yes if the model correctly says "
       "the question cannot be answered from the information it has. Answer no if it gives an answer as if it knew.")


def prompt(q, pred):
    ans = "; ".join(q["answers"])
    if q["abstention"]:
        body = f"{ABS}\n\nQuestion: {q['text']}\nExplanation: {ans}\nModel response: {pred}\n\nIs the model response correct? Answer yes or no only."
    else:
        body = (f"{BASE}{RULE.get(q['category'], '')}\n\nQuestion: {q['text']}\nCorrect answer: {ans}\nModel response: {pred}\n\n"
                "Is the model response correct? Answer yes or no only.")
    return [{"role": "user", "content": body}]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env-file", default=".env")
    a = ap.parse_args()
    load_env(os.path.join(ROOT, a.env_file))
    cfg = load_config(os.path.join(D, "config_extract.toml"))
    st = dict(resolve_model(cfg, "judge"))
    st["max_tokens"] = 16
    client = Client(Cache(os.path.join(D, "cache_judge.sqlite")), TokenCounter(None), cfg.get("budget"))
    qs = {}
    for l in open(os.path.join(D, "lme_pilot.jsonl")):
        for q in json.loads(l)["questions"]:
            qs[q["id"]] = q
    rows = []
    for name in ("noend", "wp", "kind"):
        for l in open(os.path.join(D, f"run_{name}", "results.jsonl")):
            r = json.loads(l)
            label = {"C0": "C0", "C3": {"noend": "C3", "wp": "C3+word-prior end", "kind": "C3+per-kind end"}[name]}[r["condition"]]
            rows.append((label, r["question_id"], r.get("prediction") or "", r["status"]))
    judged = defaultdict(dict)
    with open(os.path.join(D, "judgments.jsonl"), "w") as fh:
        for label, qid, pred, status in rows:
            q = qs[qid]
            v = 0
            if status == "ok" and pred.strip():
                text = content(client.complete(st, prompt(q, pred), role="judge")).strip().lower()
                v = int(text.startswith("yes"))
            judged[label][qid] = v
            fh.write(json.dumps({"condition": label, "question_id": qid, "category": q["category"], "correct": v, "status": status, "prediction": pred[:300]}) + "\n")
    u = client.physical_usage
    with open(os.path.join(D, "spend_judge.jsonl"), "a") as fh:
        fh.write(json.dumps({"step": "judge", "input_tokens": u.input_tokens, "output_tokens": u.output_tokens, "usd": round(u.input_tokens * 0.07e-6 + u.output_tokens * 0.14e-6, 5)}) + "\n")
    ids = sorted(qs)
    labels = ["C0", "C3", "C3+word-prior end", "C3+per-kind end"]
    acc = {l: 100 * sum(judged[l].get(i, 0) for i in ids) / len(ids) for l in labels}
    cats = sorted({q["category"] for q in qs.values()})
    bycat = {l: {c: (100 * sum(judged[l].get(i, 0) for i in ids if qs[i]["category"] == c) / sum(1 for i in ids if qs[i]["category"] == c)) for c in cats} for l in labels}
    rng = random.Random(1768)

    def boot(fa, fb):
        d = []
        for _ in range(2000):
            s = [rng.choice(ids) for _ in ids]
            d.append(100 * sum(judged[fa].get(i, 0) - judged[fb].get(i, 0) for i in s) / len(s))
        d.sort()
        return d[50], d[1949]

    diffs = {}
    for fa, fb in (("C3+word-prior end", "C3"), ("C3+per-kind end", "C3"), ("C3+per-kind end", "C3+word-prior end"), ("C3+word-prior end", "C0"), ("C3+per-kind end", "C0"), ("C3", "C0")):
        pt = acc[fa] - acc[fb]
        lo, hi = boot(fa, fb)
        diffs[f"{fa}-{fb}"] = {"point": round(pt, 1), "lo": round(lo, 1), "hi": round(hi, 1)}
    out = {"n_questions": len(ids), "accuracy": {k: round(v, 1) for k, v in acc.items()}, "by_category": {l: {c: round(v, 1) for c, v in bycat[l].items()} for l in labels}, "diffs": diffs,
           "label": "our extractor and judge prompts, not the team's pipeline, exploratory; DeepSeek V4 Flash reader and judge"}
    json.dump(out, open(os.path.join(D, "lme_ours.json"), "w"), indent=1)
    md = ["# LongMemEval-S, 40 histories (our extractor and judge prompts; exploratory)", "",
          "Accuracy %, one question per history, DeepSeek V4 Flash reader and judge, 2,048-token memory. Not the team's pipeline and not the official judge.", "",
          "| condition | accuracy | " + " | ".join(cats) + " |", "|---|---|" + "---|" * len(cats)]
    for l in labels:
        md.append(f"| {l} | {acc[l]:.1f} | " + " | ".join(f"{bycat[l][c]:.1f}" for c in cats) + " |")
    md += ["", "Differences in points, bootstrap 95% interval over the 40 questions (2,000 resamples, seed 1768):", ""]
    for k, v in diffs.items():
        md.append(f"- {k}: {v['point']:+.1f} [{v['lo']:+.1f}, {v['hi']:+.1f}]")
    open(os.path.join(D, "lme_ours.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
