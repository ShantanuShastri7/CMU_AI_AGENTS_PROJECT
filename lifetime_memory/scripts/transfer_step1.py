"""Step 1 of the transfer test: lifetime predictors on the teammate's hidden-update facts (no reader).

Usage: .venv/bin/python -I -B scripts/transfer_step1.py --env-file <env file>            # model calls + dev scores only
       .venv/bin/python -I -B scripts/transfer_step1.py --env-file <env file> --test     # scores the test facts once
Reads (read-only) data/cbt/silent_expiration/review.csv, selection_dev.json and selection_test.json from the teammate repo
(git show, no checkout, nothing written there). Per fact: age at the hidden arm's question date (truth: ended) and at the
still_true arm's question date (truth: holds). A predictor gives a lifetime; ended if age > lifetime.
Predictors: one tuned age threshold (dev facts only), word prior (UDS head-verb table, shift fitted on Memora dev),
zero-shot duration bucket, per-kind lifetime (Memora dev lifetimes, kind read by a model). Tuned variants use dev facts only.
Writes results/transfer/step1_dev.md (always), step1_test.md and step1.json (with --test, refused if test_touch.log exists).
Model: the reader of results/lme_ours/config_extract.toml. Course credit; cost logged to results/transfer/spend_step1.jsonl.
"""
import argparse, csv, io, json, math, os, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from threading import local

import numpy as np

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas.api import Cache, Client, content  # noqa: E402
from memory_canvas.config import load_config, load_env, resolve_model  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from vh import buckets, masked_eval as E, masked_models as MM, predictors  # noqa: E402

REPO = os.path.expanduser("~/work-data/11768/teammate-repo")
BR = "origin/sanath/confirm-before-trust"
D = os.path.join(ROOT, "results", "transfer")
CFG = os.path.join(ROOT, "results", "lme_ours", "config_extract.toml")
DAY = buckets.DAY
SEED, NBOOT = 1768, 2000

VERB_Q = ("Statement: {s}\n\nWhat is the main verb of the user's own claim in this statement, as a lemma "
          "(for example: run, move, own, prefer)? If the claim has no verb, give the verb that fits it best.\nAnswer with that single word only.")
DUR_Q = ("Statement: {s}\n\nSuppose this statement is stored as a fact about the user. Counting from when it was written, "
         "how long does what it describes stay true? " + MM.CHOICES)


def git_show(path):
    return subprocess.run(["git", "-C", REPO, "show", f"{BR}:{path}"], check=True, capture_output=True, text=True).stdout


def load_facts():
    rows = [r for r in csv.DictReader(io.StringIO(git_show("data/cbt/silent_expiration/review.csv"))) if r["keep"].strip().lower() == "yes"]
    dev = set(json.loads(git_show("data/cbt/silent_expiration/selection_dev.json"))["probe_ids"])
    test = set(json.loads(git_show("data/cbt/silent_expiration/selection_test.json"))["probe_ids"])
    out = []
    for r in rows:
        pid = r["probe_id"]
        assert (pid in dev) != (pid in test), pid
        out.append({"id": pid, "split": "dev" if pid in dev else "test", "question": r["question"], "old": r["proposed_old_value"],
                    "age_h": float(r["age_hidden_days"]), "age_s": float(r["age_still_true_days"]),
                    "statement": f'The user\'s answer to "{r["question"]}" was {r["proposed_old_value"]}.'})
    assert len(out) == 44 and sum(f["split"] == "dev" for f in out) == 12
    return out


def ask_all(facts, env_file):
    load_env(os.path.join(ROOT, env_file))
    cfg = load_config(CFG)
    st = dict(resolve_model(cfg, "reader")); st["max_tokens"] = 8
    tl, clients = local(), []
    jobs = [(f["id"], k, q.format(s=f["statement"])) for f in facts for k, q in (("verb", VERB_Q), ("kind", MM.kind_prompt({"statement": f["statement"]})), ("dur", DUR_Q))]
    jobs = [(i, k, (q if k != "kind" else q)) for i, k, q in jobs]

    def one(j):
        i, k, q = j
        if not hasattr(tl, "c"):
            tl.c = Client(Cache(os.path.join(D, f"cache_{len(clients)}.sqlite")), TokenCounter(None), cfg.get("budget"))
            clients.append(tl.c)
        try:
            return i, k, content(tl.c.complete(st, [{"role": "user", "content": q}], role="reader")).strip()
        except Exception as exc:
            return i, k, "ERR " + type(exc).__name__
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(one, jobs))
    usd = sum(c.physical_usage.input_tokens * 0.07e-6 + c.physical_usage.output_tokens * 0.14e-6 for c in clients)
    with open(os.path.join(D, "spend_step1.jsonl"), "a") as fh:
        fh.write(json.dumps({"step": "step1 model calls", "calls": sum(c.physical_usage.calls for c in clients), "usd": round(usd, 5)}) + "\n")
    rep = {}
    for i, k, t in got:
        rep.setdefault(i, {})[k] = t
    return rep, usd


def memora_fits():
    recs = []
    for n in ("weekly", "monthly", "quarterly"):
        recs += [r for r in (json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", f"{n}.jsonl"))) if r["split"] == "dev"]
    items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
    table, glob_b = predictors.lexical_table([it for it in items if it["split"] == "train"])
    pairs = E.group_pairs(recs)
    shift = E.WordPrior(table, glob_b).fit(pairs, None).shift
    taus = E.ByKey("kind").fit(pairs, None).taus
    return table, glob_b, shift, taus


def bucket_of(text):
    t = (text or "").strip().lower().strip(".")
    return buckets.INDEX.get(t)


def lifetimes(facts, rep, table, glob_b, shift, taus):
    """days per predictor per fact (inf = never ends); also the raw readouts."""
    out = {}
    med = predictors.median_bucket([b for b in (bucket_of(rep[f["id"]]["dur"]) for f in facts) if b is not None]) if False else None
    for f in facts:
        r = rep[f["id"]]
        verb = "".join(c for c in r["verb"].lower() if c.isalpha())
        b_w = table.get(verb, glob_b)
        b_d = bucket_of(r["dur"])
        b_d = glob_b if b_d is None else b_d
        kind = MM.parse_kind(r["kind"])
        out[f["id"]] = {
            "word_prior": buckets.point(b_w) / DAY * math.exp(shift),
            "zero_shot": buckets.point(b_d) / DAY,
            "per_kind": float(taus.get(kind, math.inf)) if kind else math.inf,
            "verb": verb, "verb_in_table": verb in table, "dur_bucket": buckets.NAMES[b_d], "kind": kind,
            "word_prior_b": b_w, "zero_shot_b": b_d,
        }
    return out


def fact_scores(fs, tau):
    """per fact: (hidden correct + still_true correct) / 2, a lifetime tau in days per fact (callable)."""
    return np.array([0.5 * (f["age_h"] > tau(f)) + 0.5 * (f["age_s"] <= tau(f)) for f in fs])


def tune_threshold(dev):
    ages = sorted({f["age_h"] for f in dev} | {f["age_s"] for f in dev})
    cands = [0.0] + [(a + b) / 2 for a, b in zip(ages, ages[1:])] + [ages[-1] * 2]
    sc = [fact_scores(dev, lambda f, c=c: c).mean() for c in cands]
    best = [c for c, s in zip(cands, sc) if s >= max(sc) - 1e-9]
    return best[len(best) // 2], max(sc)


def tune_shift(dev, base):
    grid = np.linspace(-6, 6, 121)
    sc = [fact_scores(dev, lambda f, s=s: base[f["id"]] * math.exp(s)).mean() for s in grid]
    best = [g for g, s in zip(grid, sc) if s >= max(sc) - 1e-9]
    return float(best[len(best) // 2])


def boot(fs, arrs, n=NBOOT, seed=SEED):
    rng = random.Random(seed)
    idx = [[rng.randrange(len(fs)) for _ in fs] for _ in range(n)]
    return {k: np.array([a[i].mean() for i in idx]) for k, a in arrs.items()}, idx


def ci(x):
    return float(np.percentile(x, 2.5)), float(np.percentile(x, 97.5))


def table(fs, preds, ref, title, ref_note):
    arrs = {k: v for k, v in preds.items()}
    bs, idx = boot(fs, arrs)
    lines = [f"## {title}", "", f"{len(fs)} facts, {2*len(fs)} items (hidden = ended, still_true = holds). Balanced accuracy %, bootstrap 95% over facts ({NBOOT} resamples, seed {SEED}).", "",
             f"| predictor | balanced accuracy | vs 50 | vs {ref_note} |", "|---|---|---|---|"]
    res = {}
    for k, a in arrs.items():
        pt = 100 * a.mean(); lo, hi = ci(100 * bs[k])
        if k == ref:
            d = "-"
        else:
            dd = 100 * (np.array([arrs[k][i].mean() - arrs[ref][i].mean() for i in idx]))
            dl, dh = ci(dd); d = f"{100*(a.mean()-arrs[ref].mean()):+.1f} [{dl:+.1f}, {dh:+.1f}]"
        lines.append(f"| {k} | {pt:.1f} [{lo:.1f}, {hi:.1f}] | {pt-50:+.1f} | {d} |")
        res[k] = {"ba": round(pt, 1), "lo": round(lo, 1), "hi": round(hi, 1), "vs_ref": d}
    return "\n".join(lines) + "\n", res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env-file", required=True)
    ap.add_argument("--test", action="store_true")
    a = ap.parse_args()
    os.makedirs(D, exist_ok=True)
    facts = load_facts()
    rep, usd = ask_all(facts, a.env_file)
    json.dump(rep, open(os.path.join(D, "readouts.json"), "w"), indent=1)
    table_, glob_b, shift, taus = memora_fits()
    lf = lifetimes(facts, rep, table_, glob_b, shift, taus)
    dev = [f for f in facts if f["split"] == "dev"]; test = [f for f in facts if f["split"] == "test"]
    thr, thr_dev = tune_threshold(dev)
    sh_w = tune_shift(dev, {f["id"]: buckets.point(lf[f["id"]]["word_prior_b"]) / DAY for f in facts})
    sh_z = tune_shift(dev, {f["id"]: lf[f["id"]]["zero_shot"] for f in facts})

    def preds(fs):
        P = {"tuned age threshold (dev)": fact_scores(fs, lambda f: thr),
             "word prior (Memora shift)": fact_scores(fs, lambda f: lf[f["id"]]["word_prior"]),
             "zero-shot duration (shift 0)": fact_scores(fs, lambda f: lf[f["id"]]["zero_shot"]),
             "per-kind (Memora lifetimes)": fact_scores(fs, lambda f: lf[f["id"]]["per_kind"]),
             "word prior (shift tuned on 12 dev)": fact_scores(fs, lambda f: buckets.point(lf[f["id"]]["word_prior_b"]) / DAY * math.exp(sh_w)),
             "zero-shot duration (shift tuned on 12 dev)": fact_scores(fs, lambda f: lf[f["id"]]["zero_shot"] * math.exp(sh_z)),
             "never ends": fact_scores(fs, lambda f: math.inf), "always ends": fact_scores(fs, lambda f: 0.0)}
        return P
    ref = "tuned age threshold (dev)"
    kinds = {}
    for f in facts:
        kinds[str(lf[f["id"]]["kind"])] = kinds.get(str(lf[f["id"]]["kind"]), 0) + 1
    head = ["# Step 1: lifetime predictors on the teammate's hidden-update facts", "",
            f"Tuned age threshold: {thr:.1f} days (dev balanced accuracy {100*thr_dev:.1f}). Memora word-prior shift {shift:.2f}; shift tuned on dev: word prior {sh_w:+.2f}, zero-shot {sh_z:+.2f} (ln units). Memora kind lifetimes (days): " + json.dumps({str(k): (None if math.isinf(v) else round(float(v), 2)) for k, v in taus.items()}) + ".",
            f"Kind read by the model, all 44 facts: {json.dumps(kinds)}. Verb found in the UDS table: {sum(lf[f['id']]['verb_in_table'] for f in facts)} of 44.", ""]
    md, res = table(dev, preds(dev), ref, "Dev (12 facts; tuned values were fitted here, so the tuned rows are optimistic)", "tuned threshold")
    open(os.path.join(D, "step1_dev.md"), "w").write("\n".join(head) + md)
    print("\n".join(head) + md)
    if a.test:
        tp = os.path.join(D, "test_touch.log")
        if os.path.exists(tp):
            sys.exit("test already scored once; refusing")
        mt, rt = table(test, preds(test), ref, "Test (32 facts, scored once)", "tuned threshold")
        theirs = fact_scores(test, lambda f: 7.0)
        open(os.path.join(D, "step1_test.md"), "w").write("\n".join(head) + mt + f"\nReference, labelled as the teammate's reading: age over 7 days = ended, a cut-off they report as best on test (not tuned on dev): {100*theirs.mean():.1f}.\n")
        json.dump({"threshold_days": thr, "dev": res, "test": rt, "kinds": kinds, "shifts": {"memora": shift, "word_dev": sh_w, "zero_dev": sh_z}}, open(os.path.join(D, "step1.json"), "w"), indent=1)
        open(tp, "a").write(f"test scored once\n")
        print(mt)
    print("spend usd", round(usd, 4))


if __name__ == "__main__":
    main()
