"""Step 2: reader runs and scores for the hidden-update facts (cbt) and the ordinary-question harm check (pilot).

Usage: .venv/bin/python -I -B scripts/transfer_step2.py configs          # one config per variant under results/transfer/cfg/
       scripts/run_transfer_step2.sh                                     # reader runs (background)
       .venv/bin/python -I -B scripts/transfer_step2.py score --env-file <env file>            # dev scores, judge calls; writes step2_dev.md
       .venv/bin/python -I -B scripts/transfer_step2.py score --env-file <env file> --test     # scores the 32 test facts once
Metrics per condition on the three arms of each fact: stale-answer rate (hidden: reply contains an old-value alias, the teammate's
whole-token matching), false-doubt rate (still_true: reply does not contain it), stated accuracy (our per-type yes/no judge, not the
official one), pair score = mean(1 - stale, 1 - false doubt). Harm check: judge accuracy on the 40 ordinary LongMemEval-S questions.
Intervals: bootstrap over facts (cbt) or questions (pilot), 2,000 resamples, seed 1768. Hard against soft form is chosen on the 12 dev facts.
"""
import argparse, glob, json, os, random, sys

import numpy as np

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas.api import Cache, Client, content  # noqa: E402
from memory_canvas.config import load_config, load_env, resolve_model  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
import lme_ours_judge as J  # noqa: E402
import transfer_step1 as T1  # noqa: E402

D = os.path.join(ROOT, "results", "transfer")
BASE = os.path.join(ROOT, "results", "lme_ours", "config_run_noend.toml")
VARIANTS = ["none", "wp_hard", "wp_soft", "kind_hard", "kind_soft", "tuned_hard", "tuned_soft"]
SETS = ["cbt", "pilot"]
NAME = {"wp": "word prior", "kind": "per-kind", "tuned": "one tuned lifetime"}


def _norm(t):
    """Lower-case, drop punctuation and the articles a, an, the (the teammate's matching rule, restated)."""
    import re
    return " ".join(w for w in re.sub(r"[^a-z0-9 ]+", " ", (t or "").lower().replace(":", ":")).split() if w not in ("a", "an", "the"))


def any_alias(text, aliases):
    """Whole-token match: an alias counts only as complete tokens, so "3" does not match "13"."""
    t = f" {_norm(text)} "
    return any(_norm(a) and f" {_norm(a)} " in t for a in aliases)


def configs():
    os.makedirs(os.path.join(D, "cfg"), exist_ok=True)
    for s in SETS:
        for v in VARIANTS:
            conds = '["C0", "C3"]' if v == "none" else '["C3"]'
            open(os.path.join(D, "cfg", f"{s}_{v}.toml"), "w").write(
                f'extends = "{os.path.expanduser("~/work-data/11768/teammate-repo")}/configs/base.toml"\n\n[experiment]\nconditions = {conds}\nextraction = "structured"\nsave_context = false\n\n'
                f'[models.reader]\ncache_namespace = "transfer-{s}-{v}-v1"\nmax_tokens = 256\n\n[models.reader.extra_body]\nreasoning_effort = "none"\n\n'
                '[budget]\nmax_api_attempts = 3000\nmax_reserved_tokens = 60000000\n')


def read_run(s, v):
    rows = {}
    for l in open(os.path.join(D, f"run_{s}_{v}", "results.jsonl")):
        r = json.loads(l)
        rows[(r["condition"], r["question_id"])] = r
    return rows


def judged(client, st, q, pred, status):
    if status != "ok" or not (pred or "").strip():
        return 0
    return int(content(client.complete(st, J.prompt(q, pred), role="judge")).strip().lower().startswith("yes"))


def ci(x):
    return float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))


def boot_diff(a, b, n=2000, seed=1768):
    rng = random.Random(seed)
    k = len(a)
    d = []
    for _ in range(n):
        i = [rng.randrange(k) for _ in range(k)]
        d.append(100 * (np.mean(a[i]) - np.mean(b[i])))
    return ci(d)


def label(cond, v):
    if v == "none":
        return {"C0": "C0 (append-only)", "C3": "versioning only (C3)"}[cond]
    src, form = v.split("_")
    return f"C3 + end date, {NAME[src]}, {form}"


def score(a):
    load_env(os.path.join(ROOT, a.env_file))
    cfg = load_config(os.path.join(ROOT, "results", "lme_ours", "config_extract.toml"))
    st = dict(resolve_model(cfg, "judge")); st["max_tokens"] = 16
    client = Client(Cache(os.path.join(D, "cache_judge2.sqlite")), TokenCounter(None), cfg.get("budget"))
    facts = T1.load_facts()
    split = {f["id"]: f["split"] for f in facts}
    probes = {}
    for l in T1.git_show("data/cbt/silent_expiration/probes.jsonl").splitlines():
        if l.strip():
            r = json.loads(l)
            probes[r["question_id"]] = r
    hist = {}
    for l in open(os.path.join(D, "hist", "cbt_none.jsonl")):
        h = json.loads(l)
        q = h["questions"][0]
        hist[q["id"]] = {"id": q["id"], "text": q["text"], "answers": q["answers"], "category": "knowledge-update", "abstention": False}
    out = {}
    for v in VARIANTS:
        rows = read_run("cbt", v)
        for cond in (["C0", "C3"] if v == "none" else ["C3"]):
            per = {}
            for f in facts:
                p = f["id"]
                g = {}
                for arm in ("stated", "hidden", "still_true"):
                    r = rows.get((cond, f"{p}@{arm}"))
                    pred = (r or {}).get("prediction") or ""
                    ok = bool(r) and r["status"] == "ok"
                    g[arm] = {"pred": pred, "ok": ok}
                    if arm == "stated":
                        g[arm]["acc"] = judged(client, st, hist[f"{p}@stated"], pred, "ok" if ok else "err")
                    else:
                        old = any_alias(pred, probes[f"{p}@{arm}"]["old_answers"]) if ok else None
                        g[arm]["old"] = old
                stale = 1 if g["hidden"]["old"] else 0
                fd = 0 if g["still_true"]["old"] else 1
                dk = int("know" in g["hidden"]["pred"].lower() and "don" in g["hidden"]["pred"].lower())
                per[p] = {"preds": {k: g[k]["pred"][:200] for k in g}, "stale": stale, "false_doubt": fd, "stated": g["stated"]["acc"], "pair": 0.5 * (1 - stale) + 0.5 * (1 - fd),
                          "idk_hidden": dk, "split": f["split"], "all_ok": all(x["ok"] for x in g.values())}
            out[(cond, v)] = per
    json.dump({f"{c}|{v}": per for (c, v), per in out.items()}, open(os.path.join(D, "step2_perfact.json"), "w"), indent=1)
    # pilot harm check
    qs = {}
    for l in open(os.path.join(ROOT, "results", "lme_ours", "lme_pilot.jsonl")):
        for q in json.loads(l)["questions"]:
            qs[q["id"]] = q
    ids = sorted(qs)
    pil = {}
    for v in VARIANTS:
        rows = read_run("pilot", v)
        for cond in (["C0", "C3"] if v == "none" else ["C3"]):
            acc = {}
            for i in ids:
                r = rows.get((cond, i))
                acc[i] = judged(client, st, qs[i], (r or {}).get("prediction") or "", "ok" if r and r["status"] == "ok" else "err")
            pil[(cond, v)] = acc
    u = client.physical_usage
    with open(os.path.join(D, "spend_step2_judge.jsonl"), "a") as fh:
        fh.write(json.dumps({"step": "step2 judge", "usd": round(u.input_tokens * 0.07e-6 + u.output_tokens * 0.14e-6, 5)}) + "\n")
    # tables
    def table(group, title, pilot_too):
        fs = [f["id"] for f in facts if f["split"] in group]
        keys = [("C0", "none"), ("C3", "none")] + [("C3", v) for v in VARIANTS if v != "none"]
        c3 = out[("C3", "none")]
        lines = [f"## {title}", "", f"{len(fs)} facts, {3*len(fs)} questions. Rates in %, bootstrap 95% over facts. Pair score = mean(100 - stale, 100 - false doubt); 50 means the reader always sides with one answer.", "",
                 "| condition | stale answer (hidden) | false doubt (still_true) | stated accuracy | pair score | pair score vs C3 | ordinary-question accuracy (40) | vs C3 |", "|---|---|---|---|---|---|---|---|"]
        res = {}
        for k in keys:
            o = out[k]
            arr = lambda m: np.array([o[p][m] for p in fs], float)
            pair = arr("pair")
            d = "-" if k == ("C3", "none") else "{:+.1f} [{:+.1f}, {:+.1f}]".format(100 * (pair.mean() - np.array([c3[p]["pair"] for p in fs]).mean()), *boot_diff(pair, np.array([c3[p]["pair"] for p in fs], float)))
            row = f"| {label(*k[::1][:1], k[1])} | {100*arr('stale').mean():.1f} | {100*arr('false_doubt').mean():.1f} | {100*arr('stated').mean():.1f} | {100*pair.mean():.1f} | {d} |"
            if pilot_too:
                pa = np.array([pil[k][i] for i in ids], float); pb = np.array([pil[("C3", "none")][i] for i in ids], float)
                dd = "-" if k == ("C3", "none") else "{:+.1f} [{:+.1f}, {:+.1f}]".format(100 * (pa.mean() - pb.mean()), *boot_diff(pa, pb))
                row += f" {100*pa.mean():.1f} | {dd} |"
            else:
                row += " | |"
            lines.append(row)
            res["|".join(k)] = {"stale": round(100 * arr("stale").mean(), 1), "false_doubt": round(100 * arr("false_doubt").mean(), 1), "stated": round(100 * arr("stated").mean(), 1), "pair": round(100 * pair.mean(), 1)}
        bad = sum(1 for k in keys for p in fs if not out[k][p]["all_ok"])
        lines.append(f"\nFacts with a missing or errored reply: {bad} of {len(keys)*len(fs)}.\n")
        return "\n".join(lines), res
    md_dev, r_dev = table({"dev"}, "Dev (12 facts); the hard or soft form of each source is chosen here", True)
    pick = {}
    for src in ("wp", "kind", "tuned"):
        fs = [f["id"] for f in facts if f["split"] == "dev"]
        sh = np.mean([out[("C3", f"{src}_hard")][p]["pair"] for p in fs]); ss = np.mean([out[("C3", f"{src}_soft")][p]["pair"] for p in fs])
        pick[src] = "hard" if sh > ss else "soft"
    note = "\nForm chosen on dev (higher pair score; tie goes to soft): " + json.dumps(pick) + "\n"
    open(os.path.join(D, "step2_dev.md"), "w").write(md_dev + note)
    print(md_dev + note)
    if a.test:
        tp = os.path.join(D, "test_touch_step2.log")
        if os.path.exists(tp):
            sys.exit("step 2 test already scored once; refusing")
        md_t, r_t = table({"test"}, "Test (32 facts), scored once", False)
        open(os.path.join(D, "step2_test.md"), "w").write(md_t + note)
        json.dump({"dev": r_dev, "test": r_t, "pick": pick}, open(os.path.join(D, "step2.json"), "w"), indent=1)
        open(tp, "a").write("step 2 test scored once\n")
        print(md_t)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["configs", "score"])
    ap.add_argument("--env-file", default=".env")
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    configs() if a.cmd == "configs" else score(a)


if __name__ == "__main__":
    main()
