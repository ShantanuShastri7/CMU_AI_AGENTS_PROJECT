"""Score the no-model predictors on masked-update probes. Dev by default; the test split is refused unless --split test --final passes the freeze gate.

Usage: .venv/bin/python scripts/score_masked.py [--out results/masked] [--n-boot 2000]
       .venv/bin/python scripts/score_masked.py --split test --final   (gated: needs docs/freeze/manifest.txt matching, no results/masked/test_touch.log; fits on all dev personas, scores test once, writes results/masked/test_*.md)
Reads data/masked/{weekly,monthly,quarterly,lme}.jsonl, keeps records with split == "dev", scores
never-expire, always-expire, one tuned lifetime, per-class and per-kind lifetime, newest-first, the word prior
and the endpoint oracle. Tuning is leave-one-persona-out inside dev. Writes
  <out>/dev_memora.md, <out>/dev_lme.md   tables (balanced accuracy %, intervals, tokens, cost estimates)
  <out>/dev_summary.json                  headline numbers
  <out>/dev_cases.jsonl                   dev probes the strongest baseline and the word prior answer wrongly (error analysis)
Needs data/processed/items.jsonl (word-prior table, train split only). Calls no model.
"""
import argparse, collections, json, math, os, sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import masked, masked_eval as E, masked_models as MM, predictors, readout

ROOT = os.path.join(os.path.dirname(__file__), "..")
PERIODS = ["weekly", "monthly", "quarterly"]
PRICE_IN, PRICE_OUT = 0.07 / 1e6, 0.14 / 1e6  # Sail Flash, dollars per token (estimates only; nothing is run)
PROMPT_OVERHEAD = 120


def load_dev(names):
    recs = []
    for n in names:
        for l in open(os.path.join(ROOT, "data", "masked", f"{n}.jsonl")):
            r = json.loads(l)
            if r["split"] == "dev":
                recs.append(r)
    return recs


def sessions_for(recs, mroot):
    out = {}
    for r in recs:
        k = (r["set"], r["persona"])
        if r["set"] != "lme" and k not in out:
            out[k] = masked.load_persona(mroot, *k)[0]
    return out


def fmt_ci(ci):
    return f"[{ci[0]:.1f}, {ci[1]:.1f}]"


def fmt_d(v, ci):
    return f"{v:+.1f} [{ci[0]:+.1f}, {ci[1]:+.1f}]"


def run_set(recs, ctx, preds, n_boot, label):
    pairs = E.group_pairs(recs)
    res = {"n_pairs": len(pairs), "personas": sorted({m["persona"] for m, _ in pairs})}
    maps, scores = {}, {}
    for name, p in preds.items():
        if isinstance(p, (E.Never, E.Always, E.Oracle)):
            m = E.predict_all(p, recs, ctx)
        else:
            m = E.lopo_predictions(p, pairs, ctx)
        maps[name] = m
        scores[name] = E.pair_scores(pairs, m)
    return pairs, maps, scores


FIT = {"never_expire": "none", "always_expire": "none", "one_tuned_lifetime": "fitted on Memora dev",
       "per_class_lifetime": "fitted on Memora dev", "per_kind_lifetime": "fitted on Memora dev; uses the benchmark's category field",
       "newest_first": "fitted on Memora dev", "word_prior": "table from UDS labels; shift fitted on Memora dev",
       "zero_shot_readout": "no fitting; shift fitted on Memora dev", "zero_shot_staystrue": "no fitting; shift fitted on Memora dev (UDS v2content wording)", "zero_shot_unshifted": "no fitting at all (bucket midpoint literal; added after seeing the shifted row, diagnostic)", "uds_probe_qwen3_8b": "fitted on UDS-Time train labels; one shift fitted on Memora dev",
       "read_time_baseline": "no fitting", "per_kind_inferred_by_model": "per-kind lifetimes fitted on Memora dev; kind read by a model",
       "endpoint_oracle": "reads gold (plumbing)"}


def table(pairs, scores, names, n_boot, bands_present):
    lines = ["| method | fitting | pooled | " + " | ".join(f"{masked.BAND_NAMES[b]} (n={int((E.band_ids(pairs)==b).sum())})" for b in bands_present) + " |",
             "|---|---|---|" + "---|" * len(bands_present)]
    for n in names:
        s = scores[n]
        ci, _ = E.boot([s], pairs, n=n_boot, by="persona")
        row = [f"{E.ba(s):.1f} {fmt_ci(ci[0])}"]
        for b in bands_present:
            row.append(f"{E.ba(s, E.band_ids(pairs) == b):.1f}")
        lines.append(f"| {n} | {FIT.get(n, '')} | " + " | ".join(row) + " |")
    return lines


# ----------------------------------------------------------------------------- gated test mode

def fit_on_dev(preds, dev_pairs, ctx):
    """Fit every fitted predictor on the dev pairs only (all five dev personas)."""
    assert dev_pairs and all(m["split"] == "dev" and c["split"] == "dev" for m, c in dev_pairs), "fitting data must be dev only"
    return {n: p.fit(dev_pairs, ctx) for n, p in preds.items()}


def load_split(root, split):
    recs = []
    for n in PERIODS:
        for l in open(os.path.join(root, "data", "masked", f"{n}.jsonl")):
            r = json.loads(l)
            if r["split"] == split:
                recs.append(r)
    return recs


def build_final_preds(root, ids, glob):
    """All rows from cached replies for dev and test ids together (replies for test statements are read here, never scored before the gate)."""
    rd = lambda tag: {json.loads(l)["id"].split("::", 1)[1]: json.loads(l) for f in (tag, "test_" + tag)
                      for l in open(os.path.join(root, "data", "masked", "replies", f + ".jsonl"))}
    rep = {t: rd(t) for t in ("readout", "stays", "readtime", "kind")}
    for t in rep:
        missing = ids - set(rep[t])
        if missing:
            sys.exit(f"refused: {len(missing)} ids have no {t} reply")
    items = [json.loads(l) for l in open(os.path.join(root, "data", "processed", "items.jsonl"))]
    tw, gl = predictors.lexical_table([it for it in items if it["split"] == "train"])
    preds = {"never_expire": E.Never(), "always_expire": E.Always(), "one_tuned_lifetime": E.Fixed(),
             "per_class_lifetime": E.ByKey("cls"), "per_kind_lifetime": E.ByKey("kind"), "newest_first": E.NewestFirst(),
             "word_prior": E.WordPrior(tw, gl),
             "zero_shot_readout": E.ModelBucket("zero_shot_readout", {i: readout.bucket(rep["readout"][i]) for i in ids}, gl),
             "zero_shot_staystrue": E.ModelBucket("zero_shot_staystrue", {i: readout.bucket(rep["stays"][i]) for i in ids}, gl),
             "read_time_baseline": E.ReadTime({i: MM.parse_yesno(rep["readtime"][i]["text"]) for i in ids}),
             "per_kind_inferred_by_model": E.KindInferred({i: MM.parse_kind(rep["kind"][i]["text"]) for i in ids})}
    pp = next((q for q in (os.path.join(root, "data", "predictions", n_) for n_ in ("qwen3_8b_probe_masked_all_test.jsonl",)) if os.path.exists(q)), "")
    if pp:
        pr = {json.loads(l)["id"].split("::", 1)[1]: json.loads(l) for l in open(pp)}
        if ids <= set(pr):
            preds["uds_probe_qwen3_8b"] = E.ModelBucket("uds_probe_qwen3_8b", {i: readout.bucket(pr[i]) for i in ids}, gl)
    preds["endpoint_oracle"] = E.Oracle()
    return preds


def score_test(a, root):
    """Fit on all five dev personas, score the five test personas once, write results/masked/test_*.md."""
    dev, test = load_split(root, "dev"), load_split(root, "test")
    assert dev and test and not ({r["persona"] for r in dev} & {r["persona"] for r in test})
    ids = {r["id"] for r in dev + test}
    ctx = E.Ctx(sessions_for(dev + test, a.memora_root))
    preds = build_final_preds(root, ids, None)
    dev_pairs, pairs = E.group_pairs(dev), E.group_pairs(test)
    fitted = fit_on_dev(preds, dev_pairs, ctx)
    maps = {n: E.predict_all(f, test, ctx) for n, f in fitted.items()}
    scores = {n: E.pair_scores(pairs, m) for n, m in maps.items()}
    bands = sorted(set(E.band_ids(pairs).tolist()))
    base = "per_kind_lifetime"
    L = ["# Masked updates, Memora, TEST personas (one scoring, generated by scripts/score_masked.py --split test --final)", "",
         f"Test personas: {', '.join(sorted({m['persona'] for m, _ in pairs}))}. Pairs: {len(pairs)}. Every fitted predictor was fitted on all five dev personas ({len(dev_pairs)} pairs). Balanced accuracy %; pooled column has a persona-cluster 95% interval (5 clusters).", ""]
    L += table(pairs, scores, list(preds), a.n_boot, bands)
    L += ["", f"## Contrast against the strongest baseline named on dev ({base}: per category, fitted on dev, uses the category field), and against the per-class rule", "",
          "| row | pooled | minus per-kind (pair-level 95%) | persona-cluster 95% | minus per-class (pair-level 95%) | outcome vs per-kind (gain >= +2 with lower bound > 0; loss: upper bound < 0; else null) |", "|---|---|---|---|---|---|"]
    out = {"n_pairs": len(pairs), "pooled": {n: E.ba(s) for n, s in scores.items()}, "contrast": {}}
    for n in preds:
        if n in (base, "endpoint_oracle", "never_expire", "always_expire"):
            continue
        _, dp = E.boot([scores[base], scores[n]], pairs, n=a.n_boot, by="pair")
        _, dc = E.boot([scores[base], scores[n]], pairs, n=a.n_boot, by="persona")
        _, dq = E.boot([scores["per_class_lifetime"], scores[n]], pairs, n=a.n_boot, by="pair")
        d = E.ba(scores[n]) - E.ba(scores[base])
        outcome = "gain" if (d >= 2 and dp[0][0] > 0) else ("loss" if dp[0][1] < 0 else "null")
        out["contrast"][n] = {"diff": d, "ci_pair": dp[0], "ci_cluster": dc[0], "outcome": outcome}
        L.append(f"| {n} | {E.ba(scores[n]):.1f} | {fmt_d(d, dp[0])} | [{dc[0][0]:+.1f}, {dc[0][1]:+.1f}] | {fmt_d(E.ba(scores[n]) - E.ba(scores['per_class_lifetime']), dq[0])} | {outcome} |")
    prefs = [r for pr in pairs for r in pr if r["input"]["kind"] == "preference"]
    L += ["", "## Declared secondary analysis: preference stratum (probe-level balanced accuracy, persona-cluster 95%, 500 resamples)", "",
          f"{sum(r['gold']['class'] == 'masked' for r in prefs)} masked, {sum(r['gold']['class'] == 'control' for r in prefs)} controls.", "",
          "| row | balanced accuracy | masked answered still true | list-subcategory controls | other controls |", "|---|---|---|---|---|"]
    import re as _re
    sub = lambda r: _re.search(r"\(([^)]*)\)\.$", r["input"]["statement"]).group(1)
    pers_p = sorted({r["persona"] for r in prefs})
    for n in preds:
        if n == "endpoint_oracle":
            continue
        def pba(sb, n=n):
            return 100 * (np.mean([not maps[n][r["id"]] for r in sb if r["gold"]["class"] == "masked"]) + np.mean([maps[n][r["id"]] for r in sb if r["gold"]["class"] == "control"])) / 2
        rng = np.random.default_rng(1768)
        vals = [pba([r for pp in rng.choice(pers_p, len(pers_p)) for r in prefs if r["persona"] == pp]) for _ in range(500)]
        y = lambda sb: 100 * np.mean([maps[n][r["id"]] for r in sb]) if sb else float("nan")
        mk = [r for r in prefs if r["gold"]["class"] == "masked"]
        cl = [r for r in prefs if r["gold"]["class"] == "control" and "list" in sub(r)]
        co = [r for r in prefs if r["gold"]["class"] == "control" and "list" not in sub(r)]
        L.append(f"| {n} | {pba(prefs):.1f} [{np.percentile(vals, 2.5):.1f}, {np.percentile(vals, 97.5):.1f}] | {y(mk):.0f}% | {y(cl):.0f}% (n={len(cl)}) | {y(co):.0f}% (n={len(co)}) |")
    if "uds_probe_qwen3_8b" not in preds:
        L += ["", "UDS-trained probe row: not included (no probe replies for the test statements at scoring time)."]
    os.makedirs(os.path.join(root, "results", "masked"), exist_ok=True)
    open(os.path.join(root, "results", "masked", "test_memora.md"), "w").write("\n".join(L) + "\n")
    json.dump(out, open(os.path.join(root, "results", "masked", "test_summary.json"), "w"), indent=1, default=str)
    return out


def run_final(a, root=ROOT, scorer=None):
    """Gate, then one scoring. Refuses without a matching manifest or if the touch log exists; the log line is written before scoring."""
    from vh import masked_freeze
    mpath = os.path.join(root, "docs", "freeze", "manifest.txt")
    log = os.path.join(root, "results", "masked", "test_touch.log")
    if not os.path.exists(mpath):
        sys.exit("refused: docs/freeze/manifest.txt does not exist (the freeze has not happened)")
    problems = masked_freeze.verify_manifest(root, mpath)
    if problems:
        sys.exit("refused: frozen state not intact: " + "; ".join(problems[:5]))
    if os.path.exists(log):
        sys.exit("refused: results/masked/test_touch.log exists, test was already scored")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    import datetime as _dt
    with open(log, "a") as f:
        f.write(f"{_dt.datetime.now().isoformat(timespec='seconds')} scored test split once; manifest {masked_freeze.sha(root, 'docs/freeze/manifest.txt')}\n")
    return (scorer or score_test)(a, root)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "masked"))
    ap.add_argument("--n-boot", type=int, default=2000)
    ap.add_argument("--split", default="dev")
    ap.add_argument("--final", action="store_true", help="with --split test: gated one-time test scoring")
    ap.add_argument("--memora-root", default=os.path.expanduser("~/work-data/11768/memora/data"))
    a = ap.parse_args()
    if a.split == "test":
        if not a.final:
            sys.exit("test scoring needs --final and a frozen manifest")
        run_final(a)
        return
    if a.split != "dev":
        sys.exit("unknown split")
    os.makedirs(a.out, exist_ok=True)
    items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
    train = [it for it in items if it["split"] == "train"]
    table_w, glob = predictors.lexical_table(train)

    # ---------------- Memora
    recs = load_dev(PERIODS)
    ctx = E.Ctx(sessions_for(recs, a.memora_root))
    preds = {"never_expire": E.Never(), "always_expire": E.Always(), "one_tuned_lifetime": E.Fixed(),
             "per_class_lifetime": E.ByKey("cls"), "per_kind_lifetime": E.ByKey("kind"),
             "newest_first": E.NewestFirst(), "word_prior": E.WordPrior(table_w, glob),
             "endpoint_oracle": E.Oracle()}
    rep = {}
    for tag in ("readout", "stays", "readtime", "kind"):
        pth = os.path.join(ROOT, "data", "masked", "replies", f"{tag}.jsonl")
        if os.path.exists(pth):
            rep[tag] = {json.loads(l)["id"].split("::", 1)[1]: json.loads(l) for l in open(pth)}
    ids = {r["id"] for r in recs}
    unparsed = {}
    if "readout" in rep and ids <= set(rep["readout"]):
        bk = {i: readout.bucket(rep["readout"][i]) for i in ids}
        unparsed["zero_shot_readout"] = sum(v is None for v in bk.values())
        preds["zero_shot_readout"] = E.ModelBucket("zero_shot_readout", bk, glob)
        preds["zero_shot_unshifted"] = E.ModelBucketUnshifted("zero_shot_unshifted", bk, glob)
    if "stays" in rep and ids <= set(rep["stays"]):
        sk = {i: readout.bucket(rep["stays"][i]) for i in ids}
        unparsed["zero_shot_staystrue"] = sum(v is None for v in sk.values())
        preds["zero_shot_staystrue"] = E.ModelBucket("zero_shot_staystrue", sk, glob)
    pp = next((p_ for p_ in (os.path.join(ROOT, "data", "predictions", n_) for n_ in ("qwen3_8b_probe_masked_all_test.jsonl", "qwen3_8b_probe_masked_test.jsonl")) if os.path.exists(p_)), "")
    if pp:
        prows = {json.loads(l)["id"].split("::", 1)[1]: json.loads(l) for l in open(pp)}
        if ids <= set(prows):
            preds["uds_probe_qwen3_8b"] = E.ModelBucket("uds_probe_qwen3_8b", {i: readout.bucket(prows[i]) for i in ids}, glob)
    if "readtime" in rep and ids <= set(rep["readtime"]):
        yn = {i: MM.parse_yesno(rep["readtime"][i]["text"]) for i in ids}
        unparsed["read_time_baseline"] = sum(v is None for v in yn.values())
        preds["read_time_baseline"] = E.ReadTime(yn)
    if "kind" in rep and ids <= set(rep["kind"]):
        kd = {i: MM.parse_kind(rep["kind"][i]["text"]) for i in ids}
        unparsed["kind_inferred"] = sum(v is None for v in kd.values())
        preds["per_kind_inferred_by_model"] = E.KindInferred(kd)
    oracle = preds.pop("endpoint_oracle")
    preds["endpoint_oracle"] = oracle
    pairs, maps, scores = run_set(recs, ctx, preds, a.n_boot, "memora")
    bands = sorted(set(E.band_ids(pairs).tolist()))
    simple = ["one_tuned_lifetime", "per_class_lifetime", "per_kind_lifetime", "newest_first"]
    best_simple = max(simple, key=lambda n: E.ba(scores[n]))
    out = {"n_pairs": len(pairs), "personas": sorted({m["persona"] for m, _ in pairs}), "strongest_simple_baseline": best_simple,
           "pooled_ba": {n: E.ba(s) for n, s in scores.items()}}

    L = ["# Masked updates, Memora, dev personas only (generated by scripts/score_masked.py)", "",
         f"Dev personas: {', '.join(out['personas'])}. Pairs (one masked + one matched control): {len(pairs)} "
         f"(weekly {sum(1 for m,_ in pairs if m['set']=='weekly')}, monthly {sum(1 for m,_ in pairs if m['set']=='monthly')}, "
         f"quarterly {sum(1 for m,_ in pairs if m['set']=='quarterly')}). Balanced accuracy %, all tuned predictors tuned "
         "leave-one-persona-out. Pooled column: 95% persona-cluster interval (5 clusters).", ""]
    L += table(pairs, scores, list(preds), a.n_boot, bands)
    # per period
    L += ["", "## By period (pooled within period)", "", "| method | weekly | monthly | quarterly |", "|---|---|---|---|"]
    per = np.array([m["set"] for m, _ in pairs])
    for n in preds:
        L.append(f"| {n} | " + " | ".join(f"{E.ba(scores[n], per == p):.1f}" for p in PERIODS) + " |")
    # contrast
    L += ["", f"## Primary contrast: word_prior minus strongest simple baseline ({best_simple}, chosen by highest pooled dev balanced accuracy)", ""]
    sw, sb = scores["word_prior"], scores[best_simple]
    ci_c, di_c = E.boot([sb, sw], pairs, n=a.n_boot, by="persona")
    ci_p, di_p = E.boot([sb, sw], pairs, n=a.n_boot, by="pair")
    diff = E.ba(sw) - E.ba(sb)
    L += [f"- Pooled: word prior {E.ba(sw):.1f}, baseline {E.ba(sb):.1f}, difference {diff:+.1f} points; "
          f"persona-cluster 95% interval [{di_c[0][0]:+.1f}, {di_c[0][1]:+.1f}]; pair-level 95% interval [{di_p[0][0]:+.1f}, {di_p[0][1]:+.1f}].",
          f"- Smallest worthwhile gain 2.0 points: {'met' if diff >= 2 and di_p[0][0] > 0 else 'not met'} (needs difference >= 2 and pair-level lower bound > 0)."]
    L += ["", "| band | n pairs | word prior | baseline | difference (pair-level 95%) |", "|---|---|---|---|---|"]
    perband = {}
    for b in bands:
        mk = E.band_ids(pairs) == b
        _, d = E.boot([sb, sw], pairs, n=a.n_boot, by="pair", band=b)
        dd = E.ba(sw, mk) - E.ba(sb, mk)
        perband[masked.BAND_NAMES[b]] = {"n": int(mk.sum()), "word_prior": E.ba(sw, mk), "baseline": E.ba(sb, mk), "diff": dd, "ci": d[0]}
        L.append(f"| {masked.BAND_NAMES[b]} | {int(mk.sum())} | {E.ba(sw, mk):.1f} | {E.ba(sb, mk):.1f} | {fmt_d(dd, d[0])} |")
    out.update({"contrast": {"word_prior": E.ba(sw), "baseline": E.ba(sb), "diff": diff, "ci_cluster": di_c[0], "ci_pair": di_p[0],
                             "per_band": perband}})
    # all baselines vs word prior
    L += ["", "## Every method minus the strongest simple baseline (pooled, pair-level 95%)", "", "| method | difference |", "|---|---|"]
    for n in preds:
        if n == best_simple:
            continue
        _, d = E.boot([sb, scores[n]], pairs, n=a.n_boot, by="pair")
        L.append(f"| {n} | {fmt_d(E.ba(scores[n]) - E.ba(sb), d[0])} |")
    L += ["", "## Word prior minus each simple baseline (pooled, pair-level 95%)", "", "| baseline | pooled baseline | word prior minus baseline |", "|---|---|---|"]
    for n in simple:
        _, d = E.boot([scores[n], sw], pairs, n=a.n_boot, by="pair")
        L.append(f"| {n} | {E.ba(scores[n]):.1f} | {fmt_d(E.ba(sw) - E.ba(scores[n]), d[0])} |")
    model_rows = [n for n in ("zero_shot_readout", "zero_shot_staystrue", "zero_shot_unshifted", "uds_probe_qwen3_8b", "read_time_baseline", "per_kind_inferred_by_model") if n in scores]
    if model_rows:
        L += ["", "## Model rows against the strongest baseline (per category, fitted on dev, uses the category field) and the word prior", "",
              "| row | pooled | minus per-kind (pair-level 95%) | minus per-class | minus word prior |", "|---|---|---|---|---|"]
        for n in model_rows:
            cells = []
            for ref in (best_simple, "per_class_lifetime", "word_prior"):
                _, d = E.boot([scores[ref], scores[n]], pairs, n=a.n_boot, by="pair")
                cells.append(fmt_d(E.ba(scores[n]) - E.ba(scores[ref]), d[0]))
            _, dc = E.boot([sb, scores[n]], pairs, n=a.n_boot, by="persona")
            L.append(f"| {n} | {E.ba(scores[n]):.1f} | {cells[0]}; cluster [{dc[0][0]:+.1f}, {dc[0][1]:+.1f}] | {cells[1]} | {cells[2]} |")
        out["model_rows"] = {n: {"pooled": E.ba(scores[n])} for n in model_rows}
        if "per_kind_inferred_by_model" in scores:
            kd = preds["per_kind_inferred_by_model"].kind_by_id
            allr = [r for pr in pairs for r in pr]
            acc = np.mean([kd.get(r["id"]) == r["input"]["kind"] for r in allr])
            L += ["", f"Kind read from the statement by the model matches the benchmark's category on {100*acc:.1f}% of dev probes (unparsed: {unparsed.get('kind_inferred', 0)}). "
                  "The rendered statements carry strong kind cues (template verbs), so this is an easy classification; it measures a model reading templated text, not free dialogue."]
        if unparsed:
            L += ["", "Unparsed model replies (counted as the global median bucket, or as 'still true' for read-time): " + json.dumps(unparsed)]
    # secondary analysis declared before the model readouts: preference stratum and its subcategory split
    import re as _re
    prefs = [r for pr in pairs for r in pr if r["input"]["kind"] == "preference"]
    def sub_of(r):
        return _re.search(r"\(([^)]*)\)\.$", r["input"]["statement"]).group(1)
    L += ["", "## Secondary analysis (declared before any model readout was scored): preference stratum, dev", "",
          f"{sum(r['gold']['class']=='masked' for r in prefs)} masked, {sum(r['gold']['class']=='control' for r in prefs)} controls. Probe-level balanced accuracy, persona-cluster 95% (500 resamples).", "",
          "| method | balanced accuracy | answers 'still true': masked, list-subcategory controls | answers 'still true': other-subcategory controls |", "|---|---|---|---|"]
    pers_p = sorted({r["persona"] for r in prefs})
    for n in preds:
        if n == "endpoint_oracle":
            continue
        def pba(sub, n=n):
            tn = np.mean([not maps[n][r["id"]] for r in sub if r["gold"]["class"] == "masked"])
            tp = np.mean([maps[n][r["id"]] for r in sub if r["gold"]["class"] == "control"])
            return 100 * (tn + tp) / 2
        rng = np.random.default_rng(1768)
        vals = [pba([r for pp in rng.choice(pers_p, len(pers_p)) for r in prefs if r["persona"] == pp]) for _ in range(500)]
        yes = lambda sub: (100 * np.mean([maps[n][r["id"]] for r in sub]) if sub else float("nan"))
        mk = [r for r in prefs if r["gold"]["class"] == "masked"]
        cl = [r for r in prefs if r["gold"]["class"] == "control" and "list" in sub_of(r)]
        co = [r for r in prefs if r["gold"]["class"] == "control" and "list" not in sub_of(r)]
        L.append(f"| {n} | {pba(prefs):.1f} [{np.percentile(vals, 2.5):.1f}, {np.percentile(vals, 97.5):.1f}] | {yes(mk):.0f}%, {yes(cl):.0f}% (n={len(mk)}, {len(cl)}) | {yes(co):.0f}% (n={len(co)}) |")
    # balance diagnostic
    L += ["", "## Gap balance inside the pairs (mean gap in days, masked vs control)", "", "| band | masked | control |", "|---|---|---|"]
    for b in bands:
        idx = [i for i, (m, c) in enumerate(pairs) if E.band_ids(pairs)[i] == b]
        L.append(f"| {masked.BAND_NAMES[b]} | {np.mean([pairs[i][0]['meta']['gap_days'] for i in idx]):.1f} | {np.mean([pairs[i][1]['meta']['gap_days'] for i in idx]):.1f} |")
    # within-kind check: probe-level balanced accuracy inside one kind, where both classes are common
    L += ["", "## Within one kind (probe-level balanced accuracy, persona-cluster 95%): is there signal beyond the category?", ""]
    allr = [r for pr in pairs for r in pr]
    for kind in sorted({r["input"]["kind"] for r in allr}):
        rk = [r for r in allr if r["input"]["kind"] == kind]
        nm_, nc_ = sum(r["gold"]["class"] == "masked" for r in rk), sum(r["gold"]["class"] == "control" for r in rk)
        if min(nm_, nc_) < 30:
            continue
        L += [f"**{kind}**: {nm_} masked, {nc_} controls.", "", "| method | balanced accuracy |", "|---|---|"]
        pers_k = sorted({r["persona"] for r in rk})
        for n in ("never_expire", "one_tuned_lifetime", "per_class_lifetime", "per_kind_lifetime", "newest_first", "word_prior"):
            def kba(sub, n=n):
                tn = np.mean([not maps[n][r["id"]] for r in sub if r["gold"]["class"] == "masked"])
                tp = np.mean([maps[n][r["id"]] for r in sub if r["gold"]["class"] == "control"])
                return 100 * (tn + tp) / 2
            rng = np.random.default_rng(1768)
            vals = [kba([r for pp in rng.choice(pers_k, len(pers_k)) for r in rk if r["persona"] == pp]) for _ in range(500)]
            L.append(f"| {n} | {kba(rk):.1f} [{np.percentile(vals, 2.5):.1f}, {np.percentile(vals, 97.5):.1f}] |")
        L.append("")
    # composition
    cnt = collections.Counter((m["input"]["kind"], m["gold"]["operation"]) for m, _ in pairs)
    ccnt = collections.Counter(c["input"]["kind"] for _, c in pairs)
    L += ["", "## Composition of dev pairs", "", "| kind | masked (delete / update) | control |", "|---|---|---|"]
    for k in sorted({k for k, _ in cnt} | set(ccnt)):
        L.append(f"| {k} | {cnt[(k,'delete')] + cnt[(k,'update')]} ({cnt[(k,'delete')]} / {cnt[(k,'update')]}) | {ccnt[k]} |")
    # fitted parameters (fit on all dev; for reading only)
    full = {n: p.fit(pairs, ctx) for n, p in preds.items() if n in simple + ["word_prior"] + ["zero_shot_readout", "zero_shot_staystrue", "uds_probe_qwen3_8b", "per_kind_inferred_by_model"]}
    L += ["", "## Parameters fitted on all dev personas (for reading; reported scores are leave-one-persona-out)", ""]
    L.append(f"- one tuned lifetime: tau = {full['one_tuned_lifetime'].tau:.1f} days")
    L.append("- per-class lifetime (days): " + ", ".join(f"{k} {v:.1f}" for k, v in sorted(full['per_class_lifetime'].taus.items())))
    L.append("- per-kind lifetime (days): " + ", ".join(f"{k} {v:.1f}" for k, v in sorted(full['per_kind_lifetime'].taus.items())))
    L.append(f"- newest-first: k = {full['newest_first'].k}")
    L.append(f"- word prior: shift = {full['word_prior'].shift:.2f} (x{math.exp(full['word_prior'].shift):.2f} on the bucket midpoints)")
    heads = collections.Counter(masked.head_word(masked.method_input(r)) for r in recs)
    covered = sum(n for h, n in heads.items() if h in table_w)
    L.append(f"- head words found in the UDS-Time train table: {covered} of {sum(heads.values())} dev probes ({100*covered/sum(heads.values()):.0f}%); the rest use the global train median bucket")
    # tokens
    st = np.mean([r["input"]["statement_tokens"] for r in recs])
    ht = {p: [r["input"]["history_tokens"] for r in recs if r["set"] == p] for p in PERIODS}
    nprob = len(recs)
    L += ["", "## Tokens per probe and estimates for readers that were NOT run", "",
          f"- Lifetime predictors (all the above except newest-first): statement only, mean {st:.0f} tokens; no model call, 0 tokens read at run time.",
          "- Newest-first reads session metadata (dates, operation types) of the visible history, no conversation text.",
          "- Source-text reader (estimated, len/4 of the visible sessions): mean / median visible-history tokens per probe: " +
          "; ".join(f"{p} {np.mean(v):,.0f} / {np.median(v):,.0f}" for p, v in ht.items()),
          f"- Not run, estimate: zero-shot readout of statement plus both dates (about {st + PROMPT_OVERHEAD:.0f} input and 3 output tokens per probe, {nprob} dev probes): "
          f"${nprob * ((st + PROMPT_OVERHEAD) * PRICE_IN + 3 * PRICE_OUT):.2f} at Sail Flash $0.07/M in, $0.14/M out.",
          "- Not run, estimate: reader given the full visible history and both dates: "
          + "; ".join(f"{p} {len(v)} probes x {np.mean(v):,.0f} tokens = {len(v) * np.mean(v) / 1e6:,.0f}M input tokens = ${len(v) * np.mean(v) * PRICE_IN:,.2f}" for p, v in ht.items())
          + ". The quarterly history does not fit a context window, so a reader would need retrieval first."]
    open(os.path.join(a.out, "dev_memora.md"), "w").write("\n".join(L) + "\n")

    # error cases: wrong answers of word prior and strongest baseline, by margin
    def margin(p, inp):
        t = p.tau_days(inp) if hasattr(p, "tau_days") else None
        g = E.gap_days(inp)
        return abs(math.log(g / t)) if t not in (None, 0.0) and math.isfinite(t) and g > 0 else 5.0
    cases = []
    for name in [n for n in ("word_prior", best_simple, "zero_shot_readout", "zero_shot_staystrue", "zero_shot_unshifted", "read_time_baseline", "per_kind_inferred_by_model", "uds_probe_qwen3_8b") if n in preds]:
        f = full.get(name) or preds[name].fit(pairs, ctx)
        for m, c in pairs:
            for r in (m, c):
                if maps[name][r["id"]] != bool(r["gold"]["holds"]):
                    cases.append({"method": name, "id": r["id"], "class": r["gold"]["class"], "kind": r["input"]["kind"],
                                  "operation": r["gold"]["operation"], "gap_days": r["meta"]["gap_days"],
                                  "replace_gap": (E.gap_days({"q_date": r["gold"]["replace_date"], "add_date": r["input"]["add_date"]})
                                                  if r["gold"]["replace_date"] else None),
                                  "answered_holds": maps[name][r["id"]], "margin": (abs(math.log(max(E.gap_days(r["input"]), 1e-9) / f.tau_for_id(r["id"]))) if hasattr(f, "tau_for_id") and f.tau_for_id(r["id"]) not in (0.0, math.inf) else (margin(f, r["input"]) if hasattr(f, "tau_days") else 5.0)),
                                  "statement": r["input"]["statement"][:160]})
    with open(os.path.join(a.out, "dev_cases.jsonl"), "w") as fh:
        for c in cases:
            fh.write(json.dumps(c) + "\n")
    out["n_wrong"] = collections.Counter(c["method"] for c in cases)

    # ---------------- LongMemEval
    lrecs = load_dev(["lme"])
    lctx = E.Ctx(lme={x["question_id"]: x for x in json.load(open(os.path.expanduser("~/work-data/11768/lme/longmemeval_s_cleaned.json")))
                      if x["question_id"] in {r["persona"] for r in lrecs}})
    lpreds = {k: v for k, v in preds.items() if k not in ("word_prior", "per_class_lifetime", "per_kind_lifetime")}
    lp, lm, ls = run_set(lrecs, lctx, lpreds, a.n_boot, "lme")
    lb = sorted(set(E.band_ids(lp).tolist()))
    LL = ["# Masked updates, LongMemEval-S cleaned, dev half only (generated by scripts/score_masked.py)", "",
          f"Dev pairs: {len(lp)} (a masked knowledge-update memory and one control from a single-evidence question). Far too few for inference: "
          "intervals are pair-level bootstrap and wide; reported separately from Memora. Word prior and per-kind rules not applicable (free text, no kind).", ""]
    LL += ["| method | pooled (pair-level 95%) | " + " | ".join(f"{masked.BAND_NAMES[b]} (n={int((E.band_ids(lp)==b).sum())})" for b in lb) + " |",
           "|---|---|" + "---|" * len(lb)]
    for n in lpreds:
        ci, _ = E.boot([ls[n]], lp, n=a.n_boot, by="pair")
        LL.append(f"| {n} | {E.ba(ls[n]):.1f} {fmt_ci(ci[0])} | " + " | ".join(f"{E.ba(ls[n], E.band_ids(lp) == b):.1f}" for b in lb) + " |")
    LL += ["", f"Masked gap days in the dev pairs: {sorted(round(m['meta']['gap_days'], 1) for m, _ in lp)}; control gaps: {sorted(round(c['meta']['gap_days'], 1) for _, c in lp)}.",
           f"Mean visible-history tokens per probe (len/4): {np.mean([r['input']['history_tokens'] for r in lrecs]):,.0f}."]
    open(os.path.join(a.out, "dev_lme.md"), "w").write("\n".join(LL) + "\n")
    out["lme"] = {"n_pairs": len(lp), "pooled_ba": {n: E.ba(s) for n, s in ls.items()}}
    json.dump(out, open(os.path.join(a.out, "dev_summary.json"), "w"), indent=1, default=str)
    print(open(os.path.join(a.out, "dev_memora.md")).read())
    print(open(os.path.join(a.out, "dev_lme.md")).read())


if __name__ == "__main__":
    main()
