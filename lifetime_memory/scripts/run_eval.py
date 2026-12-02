"""Every number in the results, from data/processed/items.jsonl and cached LLM replies.

Usage:
  python scripts/run_eval.py --split dev                    # development (tune here)
  python scripts/run_eval.py --split test --final           # held-out, run once
Options: --llm data/predictions/qwen27b_v1.jsonl (repeatable: name=path)
Writes results/<split>/summary.json, tables.md, sweep.png, agreement.png, worst_cases.jsonl.
"""
import argparse, datetime, json, math, os, sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import agreement, buckets, predictors, readout, score, stream  # noqa: E402

SEEDS = [0, 1, 2, 3, 4]
PRIMARY = dict(p_announce=0.0, p_remention=0.3)  # silent endings: the case the idea is about
SWEEP = [0.0, 0.25, 0.5, 0.75, 1.0]
TAU_GRID = [math.exp(x) for x in np.linspace(math.log(1.0), math.log(1000 * buckets.YEAR), 121)]
SHIFT_GRID = list(np.linspace(-8.0, 20.0, 113))  # natural-log multiplier on predicted lifetimes


def load_llm(path, items, fallback):
    rep = {json.loads(l)["id"]: json.loads(l) for l in open(path)}
    out, failed = {}, 0
    for it in items:
        b = readout.bucket(rep[it["id"]]) if it["id"] in rep else None
        if b is None:
            failed += 1
            b = fallback
        out[it["id"]] = b
    return out, failed


def make_facts(items, cfg_kw):
    """Facts for all seeds, concatenated; returns facts, the item for each fact, and probes."""
    facts, its = [], []
    for sd in SEEDS:
        facts += stream.generate(items, stream.StreamConfig(seed=sd, **cfg_kw))
        its += items
    return facts, its, score.Probes(facts)


def cluster_counts(facts, ttl, n_items, probes, renew=True):
    g, a = score.probe_table(facts, ttl, probes, renew)
    c = score.counts(g, a)
    # sum the per-seed rows of the same statement so the bootstrap resamples statements
    return c.reshape(len(SEEDS), n_items, 4).sum(0)


def bacc(facts, ttl, n, probes):
    return score.metrics(cluster_counts(facts, ttl, n, probes))["balanced_accuracy"]


def base_ttls(name, its, facts, train, llm):
    if name == "fixed":
        return None
    kind = "llm" if llm is not None else name
    return predictors.ttls(kind, its, facts, train_items=train, llm=llm)


def tune(cfg_kw, dev, train, llm_dev):
    """Tune, on dev only, the fixed lifetime and each bucket predictor's log-shift."""
    facts, its, pr = make_facts(dev, cfg_kw)
    n = len(dev)
    tau = max(TAU_GRID, key=lambda t: bacc(facts, [t] * len(facts), n, pr))
    shifts = {}
    for name, llm in [("lexical", None), ("type", None), ("human_other", None)] + list(llm_dev.items()):
        base = np.array(base_ttls(name, its, facts, train, llm))
        shifts[name] = max(SHIFT_GRID, key=lambda sh: bacc(facts, base * math.exp(sh), n, pr))
    return tau, shifts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--llm", action="append", default=[])
    ap.add_argument("--n_boot", type=int, default=2000)
    ap.add_argument("--tag", default="", help="suffix for the results folder (sensitivity runs)")
    ap.add_argument("--delay", default="", help="probe delay range, e.g. 1h-1y (default 1m-10y)")
    ap.add_argument("--also-window", default="",
                    help="named secondary probe window, scored in the same process and touch (tag delay<lo><hi>)")
    ap.add_argument("--remention", type=float, default=None, help="re-mention probability")
    ap.add_argument("--with-construct", action="store_true",
                    help="after the main run, also score the construct subset in the same process "
                         "(results/<split>_construct); one test-touch log line in total")
    ap.add_argument("--subset", default="", choices=["", "construct", "first_person"],
                    help="construct: particular, non-hypothetical states by UDS genericity "
                         "majority vote; first_person: sentences with I/me/my/we/us/our "
                         "(exploratory)")
    args = ap.parse_args()
    run_all(args)


def touch_log(results_dir, argv):
    """Append one line to the test-touch log. Called once per process that scores the test split."""
    os.makedirs(results_dir, exist_ok=True)
    with open(os.path.join(results_dir, "test_touch.log"), "a") as f:
        f.write(datetime.datetime.now().isoformat() + " " + " ".join(argv) + "\n")


def run_all(args, results_dir=None, evaluate_fn=None):
    """Guard the test split, log the touch once, then evaluate (and the construct subset if asked)."""
    results_dir = results_dir or os.path.join(ROOT, "results")
    evaluate_fn = evaluate_fn or evaluate
    units = {"m": buckets.MIN, "h": buckets.HOUR, "d": buckets.DAY, "y": buckets.YEAR}
    if args.delay:
        lo, hi = args.delay.split("-")
        PRIMARY["delay_min"] = float(lo[:-1]) * units[lo[-1]]
        PRIMARY["delay_max"] = float(hi[:-1]) * units[hi[-1]]
    if args.remention is not None:
        PRIMARY["p_remention"] = args.remention
    if args.split == "test":
        if not args.final:
            sys.exit("Refusing to score the held-out test split without --final.")
        touch_log(results_dir, sys.argv)
    evaluate_fn(args)
    if args.with_construct:
        import copy
        a2 = copy.copy(args)
        a2.subset, a2.tag = "construct", "construct"
        evaluate_fn(a2)
    if getattr(args, "also_window", ""):
        import copy
        lo, hi = args.also_window.split("-")
        PRIMARY["delay_min"] = float(lo[:-1]) * units[lo[-1]]
        PRIMARY["delay_max"] = float(hi[:-1]) * units[hi[-1]]
        a3 = copy.copy(args)
        a3.tag, a3.subset = "delay" + lo + hi, ""
        evaluate_fn(a3)


def evaluate(args):
    if not args.llm:
        args.llm = ["llm=data/predictions/qwen27b_v1.jsonl"]

    items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
    train = [it for it in items if it["split"] == "train"]
    dev = [it for it in items if it["split"] == "dev" and len(it["labels"]) >= 2]
    ev = [it for it in items if it["split"] == args.split and len(it["labels"]) >= 2]
    if args.subset == "construct":
        ev = [it for it in ev if it["construct"]]
    if args.subset == "first_person":
        fp = {"i", "me", "my", "we", "us", "our"}
        ev = [it for it in ev if fp & set(it["sentence"].lower().split(" "))]
    _, glob = predictors.lexical_table(train)

    llms, llms_dev, parse_fail = {}, {}, {}
    for spec in args.llm:
        name, path = spec.split("=", 1) if "=" in spec else ("llm", spec)
        p = os.path.join(ROOT, path)
        if os.path.exists(p):
            llms[name], parse_fail[name] = load_llm(p, ev, glob)
            llms_dev[name], _ = load_llm(p, dev, glob)
        else:
            print("missing LLM predictions, skipped:", p)

    # All tuning happens on dev, whatever split is being scored, separately per setting.
    tau, shifts = tune(PRIMARY, dev, train, llms_dev)
    out = {"split": args.split, "tag": args.tag, "subset": args.subset,
           "n_statements": len(ev), "seeds": SEEDS, "primary": PRIMARY,
           "tau_seconds": tau, "tau_bucket": buckets.NAMES[buckets.bucket_of(tau)],
           "parse_failures": parse_fail,
           "shifts_log": {k: float(v) for k, v in shifts.items()},
           "global_median_bucket": buckets.NAMES[glob]}

    # Part 1: predictor against human duration judgments
    lex = predictors.bucket_predictions("lexical", ev, train_items=train)
    from collections import Counter
    mode = Counter(predictors.median_bucket(it["labels"]) for it in train).most_common(1)[0][0]
    out["majority_bucket"] = buckets.NAMES[mode]
    agr = {"constant_majority": agreement.evaluate(ev, [mode] * len(ev), args.n_boot),
           "constant_median": agreement.evaluate(ev, [glob] * len(ev), args.n_boot),
           "lexical": agreement.evaluate(ev, lex, args.n_boot),
           "type": agreement.evaluate(ev, predictors.bucket_predictions("type", ev, train_items=train),
                                      args.n_boot)}
    for name, table in llms.items():
        agr[name] = agreement.evaluate(ev, [table[it["id"]] for it in ev], args.n_boot)
    out["agreement"] = agr

    # Part 2: scripted stream, primary setting, and a sweep over announced endings
    bucket_pols = ["lexical", "type"] + list(llms) + ["human_other"]
    names = (["never", "always", "fixed"] + bucket_pols + [n + "_mid" for n in bucket_pols]
             + ["fixed_norenew"] + [n + "_norenew" for n in llms])
    groups = agreement.sentence_groups(ev)

    def run(cfg_kw, tau, shifts):
        facts, its, pr = make_facts(ev, cfg_kw)
        cc = {}
        for n in names:
            renew = not n.endswith("_norenew")
            base = n.replace("_mid", "").replace("_norenew", "")
            sh = 0.0 if n.endswith("_mid") else shifts.get(base, 0.0)
            if base in llms:
                t = predictors.ttls("llm", its, facts, llm=llms[base], shift=sh)
            else:
                t = predictors.ttls(base, its, facts, train_items=train, tau=tau, shift=sh)
            cc[n] = cluster_counts(facts, t, len(ev), pr, renew)
        return cc

    cc = run(PRIMARY, tau, shifts)
    out["stream_primary"] = score.bootstrap(cc, args.n_boot, ref="fixed", groups=groups)
    out["stream_primary_vs_never"] = {n: v["bacc_minus_never"] for n, v in
                                      score.bootstrap(cc, args.n_boot, ref="never", groups=groups).items()
                                      if "bacc_minus_never" in v}
    sweep, sweep_diff = {}, {}
    for p in SWEEP:
        cfg = dict(PRIMARY, p_announce=p)
        t_p, s_p = tune(cfg, dev, train, llms_dev)
        c2 = run(cfg, t_p, s_p)
        sweep[str(p)] = {n: score.metrics(c)["balanced_accuracy"] for n, c in c2.items()}
        bs = score.bootstrap(c2, max(200, args.n_boot // 4), ref="fixed", groups=groups)
        sweep_diff[str(p)] = {n: v["bacc_minus_fixed"] for n, v in bs.items() if "bacc_minus_fixed" in v}
    out["sweep_p_announce"] = sweep
    out["sweep_minus_fixed"] = sweep_diff

    d = os.path.join(ROOT, "results", args.split + (("_" + args.tag) if args.tag else ""))
    os.makedirs(d, exist_ok=True)
    json.dump(out, open(os.path.join(d, "summary.json"), "w"), indent=1)
    write_tables(out, d)
    plot(out, d)
    if llms:
        dump_worst(ev, llms[next(iter(llms))], lex, d)
    print(open(os.path.join(d, "tables.md")).read())


def fmt(v, pct=True):
    k = 100 if pct else 1
    return f"{v[0]*k:.1f} [{v[1]*k:.1f}, {v[2]*k:.1f}]" if pct else f"{v[0]:.2f} [{v[1]:.2f}, {v[2]:.2f}]"


def write_tables(out, d):
    L = [f"# Results — {out['split']} split{(' / ' + out['subset']) if out.get('subset') else ''} "
         f"({out['n_statements']} statements)\n",
         f"Fixed lifetime tuned on dev: {out['tau_seconds']:.0f} s (bucket: {out['tau_bucket']}). "
         f"LLM parse failures: {out['parse_failures']}. Tuned log-shifts: "
         + ", ".join(f"{k} {v:+.2f}" for k, v in out['shifts_log'].items())
         + ". Policies ending in _mid use the bucket midpoint with no shift; _norenew ignore "
         "re-mentions (same tuned value). Intervals resample sentences.\n",
         "## 1. Predictor vs human duration judgments (held-out annotator)\n",
         "| Predictor | MAE (buckets) | Exact % | Within 1 % | MAE − human | Spearman vs median |",
         "|---|---|---|---|---|---|"]
    for n, a in out["agreement"].items():
        L.append(f"| {n} | {fmt(a['mae'], False)} | {fmt(a['exact'])} | {fmt(a['within1'])} | "
                 f"{fmt(a['mae_minus_human'], False)} | "
                 + ("—" if a['spearman_vs_median'] != a['spearman_vs_median'] else f"{a['spearman_vs_median']:.2f}") + " |")
    h = next(iter(out["agreement"].values()))
    L.append(f"| human reference (other annotators' median) | {fmt(h['human_mae'], False)} | "
             f"{fmt(h['human_exact'])} | {fmt(h['human_within1'])} | 0 | — |\n")
    L += ["## 2. Scripted stream, primary setting (no ending announced, 30% re-mentioned)\n",
          "| Policy | Balanced acc. % | Accuracy % | Stale % | Forget % | Δ bal. acc. vs fixed (pts) |",
          "|---|---|---|---|---|---|"]
    for n, m in out["stream_primary"].items():
        dd = m.get("bacc_minus_fixed")
        L.append(f"| {n} | {fmt(m['balanced_accuracy'])} | {fmt(m['accuracy'])} | {fmt(m['stale_rate'])} | "
                 f"{fmt(m['forget_rate'])} | {fmt(dd) if dd else '—'} |")
    L += ["\n## 3. Balanced accuracy % as the share of announced endings varies (each setting tuned on dev)\n",
          "| p_announce | " + " | ".join(out["sweep_p_announce"]["0.0"].keys()) + " |",
          "|---|" + "---|" * len(out["sweep_p_announce"]["0.0"])]
    for p, row in out["sweep_p_announce"].items():
        L.append(f"| {p} | " + " | ".join(f"{v*100:.1f}" for v in row.values()) + " |")
    L += ["\n## 4. Difference from the tuned fixed lifetime, balanced-accuracy points [95% CI]\n",
          "| p_announce | " + " | ".join(next(iter(out["sweep_minus_fixed"].values())).keys()) + " |",
          "|---|" + "---|" * len(next(iter(out["sweep_minus_fixed"].values())))]
    for p, row in out["sweep_minus_fixed"].items():
        L.append(f"| {p} | " + " | ".join(fmt(v) for v in row.values()) + " |")
    open(os.path.join(d, "tables.md"), "w").write("\n".join(L) + "\n")


def plot(out, d):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sw = out["sweep_p_announce"]
    ps = [float(p) for p in sw]
    fig, ax = plt.subplots(figsize=(6, 4))
    for n in sw["0.0"]:
        ax.plot(ps, [sw[p][n] * 100 for p in sw], marker="o", label=n)
    ax.set_xlabel("Share of fact endings that are announced (explicit contradiction)")
    ax.set_ylabel("Balanced accuracy of 'still true?' probes (%)")
    ax.set_title(f"Memory policies on the scripted stream ({out['split']})")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(d, "sweep.png"), dpi=150)
    plt.close(fig)


def dump_worst(ev, llm, lex, d):
    from vh.predictors import median_bucket
    rows = []
    for it, lx in zip(ev, lex):
        m = median_bucket(it["labels"])
        p = llm[it["id"]]
        rows.append({"id": it["id"], "err": p - m, "abs_err": abs(p - m),
                     "llm": buckets.NAMES[p], "human_median": buckets.NAMES[m],
                     "lexical": buckets.NAMES[lx],
                     "labels": [buckets.NAMES[b] for b in it["labels"]],
                     "predicate": it["predicate"], "sentence": it["sentence"]})
    rows.sort(key=lambda r: -r["abs_err"])
    with open(os.path.join(d, "worst_cases.jsonl"), "w") as f:
        for r in rows[:200]:
            f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
