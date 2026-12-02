"""Run A: a learned age-and-text classifier for "is this fact still true at the question date".

Usage: .venv/bin/python -I -B scripts/classifier_run.py --stage dev      # model choice on dev personas (leave one persona out); no test data scored
       .venv/bin/python -I -B scripts/classifier_run.py --stage test     # frozen models, Memora test pairs and the 32 hidden-update test facts, once
Plan and criteria: LIFETIME_MEMORY_TEAM_HANDOFF.md. Local compute only, no model calls, no downloads.
Variants (logistic regression, L2, written in numpy and scipy): V1 age; V2 age + TF-IDF text; V3 age + category; V4 age + category + text.
Reads data/masked/*.jsonl, results/transfer/readouts.json (kind read by a model for each hidden-update fact) and the hidden-update facts from the
teammate repo through git show (read only). Writes results/classifier/. The test stage refuses to run twice (results/classifier/test_touch.log).
"""
import argparse, importlib.util, json, math, os, re, sys
from collections import Counter

import numpy as np
from scipy.optimize import minimize

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import masked_eval as E, masked_models as MM, predictors  # noqa: E402

OUT = os.path.join(ROOT, "results", "classifier")
CS = [0.01, 0.1, 1.0, 10.0]
SEED, NB = 1768, 2000
KINDS = ["calendar_event", "document", "food_expenses", "goal", "preference", "step_tracker", "todo_list"]
VARIANTS = {"V1": (False, False), "V2": (False, True), "V3": (True, False), "V4": (True, True)}  # (category, text)
NAMES = {"V1": "age only", "V2": "age + text", "V3": "age + category", "V4": "age + category + text"}


def tok(s):
    return re.findall(r"[a-z]+", s.lower())


class Feats:
    """Fitted on training items only: numeric standardisation, kind one-hot, TF-IDF vocabulary (document frequency >= 3)."""

    def __init__(self, items, kind, text, min_df=3):
        self.kind, self.text = kind, text
        a = np.array([x["age"] for x in items])
        la = np.log1p(a)
        self.mu = np.array([la.mean(), (a / 30).mean()]); self.sd = np.array([la.std() + 1e-9, (a / 30).std() + 1e-9])
        if text:
            df = Counter(w for x in items for w in set(tok(x["text"])))
            self.vocab = {w: i for i, w in enumerate(sorted(w for w, c in df.items() if c >= min_df))}
            n = len(items)
            self.idf = np.zeros(len(self.vocab))
            for w, i in self.vocab.items():
                self.idf[i] = math.log((1 + n) / (1 + df[w])) + 1

    def X(self, items):
        a = np.array([x["age"] for x in items])
        la = np.log1p(a)
        num = (np.stack([la, a / 30], 1) - self.mu) / self.sd
        cols = [num]
        if self.kind:
            oh = np.zeros((len(items), len(KINDS)))
            for i, x in enumerate(items):
                oh[i, KINDS.index(x["kind"])] = 1
            cols += [oh, oh * num[:, :1]]
        if self.text:
            T = np.zeros((len(items), len(self.vocab)))
            for i, x in enumerate(items):
                for w in tok(x["text"]):
                    j = self.vocab.get(w)
                    if j is not None:
                        T[i, j] += 1
            T *= self.idf
            T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-9)
            cols.append(T)
        return np.hstack(cols)


def fit_lr(X, y, C):
    n, d = X.shape
    s = 2.0 * y - 1.0

    def f(w):
        z = s * (X @ w[:-1] + w[-1])
        loss = np.logaddexp(0, -z).sum() + 0.5 / C * (w[:-1] ** 2).sum()
        p = 0.5 * (1 - np.tanh(z / 2))  # sigmoid(-z)
        g = -(X * (s * p)[:, None]).sum(0)
        return loss, np.concatenate([g + w[:-1] / C, [-(s * p).sum()]])

    r = minimize(f, np.zeros(d + 1), jac=True, method="L-BFGS-B", options={"maxiter": 500})
    return r.x


def prob(w, X):
    return 1 / (1 + np.exp(-(X @ w[:-1] + w[-1])))


def item(r):
    i = r["input"]
    return {"id": r["id"], "age": E.gap_days(i), "text": i["statement"], "kind": i["kind"], "y": r["gold"]["holds"],
            "persona": r["persona"], "cls": r["gold"]["class"]}


def load(split):
    recs = []
    for p in ("weekly", "monthly", "quarterly"):
        recs += [json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", p + ".jsonl"))]
    recs = [r for r in recs if r["split"] == split]
    return recs, E.group_pairs(recs)


LISTY = re.compile(r"\(already [a-z ]+ list\)\.$")


def listy(rec):
    return bool(LISTY.search(rec["input"]["statement"]))


def diag_lines(pairs, sc, names, labels):
    """Exploratory: pairs whose control is not a list-subcategory item (list items are never replaced in Memora)."""
    keep = np.array([not listy(c) for _, c in pairs])
    sub = [p for p, k in zip(pairs, keep) if k]
    S = [sc[n][keep] for n in names]
    ci_c, di_c = E.boot(S, sub, NB, SEED, "persona")
    ci_p, di_p = E.boot(S, sub, NB, SEED, "pair")
    L = [f"{len(sub)} of {len(pairs)} pairs remain (control is not a list-subcategory item).", "", "| row | balanced accuracy [persona-cluster 95%] | minus per-category cut-off [pair-level 95%] |", "|---|---|---|"]
    for i, n in enumerate(names):
        L.append(f"| {labels.get(n, n)} | {E.ba(S[i]):.1f} {fmt_ci(ci_c[i])} | " + ("-" if i == 0 else fmt_d(E.ba(S[i]) - E.ba(S[0]), di_p[i - 1])) + " |")
    return L


def pair_ba(pairs, holds):
    return E.pair_scores(pairs, holds)


def fit_predict(train, test, kind, text, C):
    F = Feats(train, kind, text)
    w = fit_lr(F.X(train), np.array([x["y"] for x in train], float), C)
    return prob(w, F.X(test))


def lopo(items_by_persona, kind, text, C, subset=None):
    """Out-of-persona hold decisions for every item."""
    out = {}
    pers = sorted(items_by_persona)
    for p in pers:
        tr = [x for q in pers if q != p for x in items_by_persona[q] if subset is None or subset(x)]
        te = items_by_persona[p]
        pr = fit_predict(tr, te, kind, text, C)
        out.update({x["id"]: bool(v >= 0.5) for x, v in zip(te, pr)})
    return out


def fmt_ci(ci):
    return f"[{ci[0]:.1f}, {ci[1]:.1f}]"


def fmt_d(d, ci):
    return f"{d:+.1f} [{ci[0]:+.1f}, {ci[1]:+.1f}]"


def probe_ba(its, holds):
    m = [not holds[x["id"]] for x in its if x["cls"] == "masked"]
    c = [holds[x["id"]] for x in its if x["cls"] == "control"]
    return 100 * (np.mean(m) + np.mean(c)) / 2


def probe_boot(its, holds_list, n=NB):
    rng = np.random.default_rng(SEED)
    pers = sorted({x["persona"] for x in its})
    by = {p: [x for x in its if x["persona"] == p] for p in pers}
    res = [[] for _ in holds_list]
    for _ in range(n):
        s = [x for p in rng.choice(pers, len(pers)) for x in by[p]]
        for k, h in enumerate(holds_list):
            res[k].append(probe_ba(s, h))
    return [tuple(np.percentile(v, [2.5, 97.5])) for v in res]


def rules(dev_pairs, all_recs_for_predict):
    """Rule rows fitted on the given pairs; predictions for the given records."""
    train = [it for it in (json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))) if it["split"] == "train"]
    tw, gl = predictors.lexical_table(train)
    ctx = E.Ctx()
    preds = {"one_tuned_lifetime": E.Fixed(), "per_class_lifetime": E.ByKey("cls"), "per_kind_lifetime": E.ByKey("kind"), "word_prior": E.WordPrior(tw, gl)}
    return {n: E.predict_all(p.fit(dev_pairs, ctx), all_recs_for_predict, ctx) for n, p in preds.items()}


def rules_lopo(pairs, recs):
    train = [it for it in (json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))) if it["split"] == "train"]
    tw, gl = predictors.lexical_table(train)
    ctx = E.Ctx()
    preds = {"one_tuned_lifetime": E.Fixed(), "per_class_lifetime": E.ByKey("cls"), "per_kind_lifetime": E.ByKey("kind"), "word_prior": E.WordPrior(tw, gl)}
    return {n: E.lopo_predictions(p, pairs, ctx) for n, p in preds.items()}


def by_persona(its):
    d = {}
    for x in its:
        d.setdefault(x["persona"], []).append(x)
    return d


def bands(pairs, scores):
    b = E.band_ids(pairs)
    names = ["1-3", "4-7", "8-14", "15-30", "31-60", "61-120"]
    return {names[k]: float(100 * scores[b == k].mean()) for k in range(len(names)) if (b == k).any()}


# ----------------------------------------------------------------------------- hidden-update facts

def load_facts():
    spec = importlib.util.spec_from_file_location("ts1", os.path.join(ROOT, "scripts", "transfer_step1.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    facts = m.load_facts()
    kinds = json.load(open(os.path.join(ROOT, "results", "transfer", "readouts.json")))
    its = []
    for f in facts:
        k = MM.KIND_WORDS.get(kinds[f["id"]]["kind"], kinds[f["id"]]["kind"])
        assert k in KINDS, k
        for arm, age, y in (("hidden", f["age_h"], 0), ("still_true", f["age_s"], 1)):
            its.append({"id": f"{f['id']}|{arm}", "fact": f["id"], "split": f["split"], "age": age, "text": f["statement"], "kind": k, "y": y})
    return its


def fact_ba(its, holds, facts=None):
    fl = sorted({x["fact"] for x in its}) if facts is None else facts
    sc = []
    for f in fl:
        h = holds[f + "|hidden"]; s = holds[f + "|still_true"]
        sc.append((1 - h + s) / 2)
    return np.array(sc)


def fact_boot(score_vecs, n=NB):
    rng = np.random.default_rng(SEED)
    S = np.stack(score_vecs)
    idx = rng.integers(0, S.shape[1], size=(n, S.shape[1]))
    M = S[:, idx].mean(2)
    ci = [tuple(100 * np.percentile(M[i], [2.5, 97.5])) for i in range(len(S))]
    di = [tuple(100 * np.percentile(M[i] - M[0], [2.5, 97.5])) for i in range(1, len(S))]
    return ci, di


def run_facts(ditems, ch):
    import datetime as dt
    log = os.path.join(OUT, "test_touch_facts.log")
    if os.path.exists(log):
        sys.exit("hidden-update test facts already scored once; refusing")
    open(log, "w").write(f"{dt.datetime.now().isoformat(timespec='seconds')} scored the 32 hidden-update test facts once: transfer V1-V4, tuned V1, tuned V2\n")
    # ---- hidden-update facts
    fits = load_facts()
    fdev = [x for x in fits if x["split"] == "dev"]; ftest = [x for x in fits if x["split"] == "test"]
    F = ["# Run A, hidden-update facts (generated by scripts/classifier_run.py --stage facts)", "",
         "Facts: 12 dev, 32 test (the teammate's selection). Balanced accuracy % over facts, bootstrap 95% over facts (2,000 resamples, seed 1768). Category = the kind a model read from the statement (cached, `results/transfer/readouts.json`).", ""]
    res = {}
    ref_hold = {"tuned_threshold_14.15d": None}
    for split, its in (("dev", fdev), ("test", ftest)):
        res[split] = {}
        for v, (k, t) in VARIANTS.items():
            pr = fit_predict(ditems, its, k, t, ch["C"][v])
            res[split][f"transfer {v}"] = {x["id"]: bool(p >= 0.5) for x, p in zip(its, pr)}
    # tuned on the 12 dev facts (24 items): age only and age + text, C by leave-one-fact-out
    dfacts = sorted({x["fact"] for x in fdev})
    tuned = {}
    for name, (k, t) in (("tuned V1", (False, False)), ("tuned V2", (False, True))):
        best = None
        for C in CS:
            h = {}
            for f in dfacts:
                tr = [x for x in fdev if x["fact"] != f]; te = [x for x in fdev if x["fact"] == f]
                h.update({x["id"]: bool(p >= 0.5) for x, p in zip(te, fit_predict(tr, te, k, t, C))})
            s = float(fact_ba(fdev, h).mean() * 100)
            if best is None or s > best[0]:
                best = (s, C)
        tuned[name] = best
        pr = fit_predict(fdev, ftest, k, t, best[1])
        res["test"][name] = {x["id"]: bool(p >= 0.5) for x, p in zip(ftest, pr)}
        pr = fit_predict(fdev, fdev, k, t, best[1])
        res["dev"][name] = {x["id"]: bool(p >= 0.5) for x, p in zip(fdev, pr)}
    thr = 14.15
    for split, its in (("dev", fdev), ("test", ftest)):
        res[split]["one tuned age threshold (14.15 days, step 1)"] = {x["id"]: bool(x["age"] < thr) for x in its}
    for split, its in (("dev", fdev), ("test", ftest)):
        names_f = ["one tuned age threshold (14.15 days, step 1)"] + [k for k in res[split] if k != "one tuned age threshold (14.15 days, step 1)"]
        vecs = [fact_ba(its, res[split][n]) for n in names_f]
        ci, di = fact_boot(vecs)
        F += [f"## {split} ({len({x['fact'] for x in its})} facts)" + (" (tuned rows were fitted here, so they are optimistic)" if split == "dev" else ""), "",
              "| row | balanced accuracy [95% over facts] | minus tuned threshold |", "|---|---|---|"]
        for i, n in enumerate(names_f):
            F.append(f"| {n} | {vecs[i].mean() * 100:.1f} {fmt_ci(ci[i])} | " + ("-" if i == 0 else fmt_d(vecs[i].mean() * 100 - vecs[0].mean() * 100, di[i - 1])) + " |")
        F.append("")
    F += [f"L2 strength chosen by leave-one-fact-out on the 12 dev facts: tuned V1 C={tuned['tuned V1'][1]} (leave-one-out {tuned['tuned V1'][0]:.1f}), tuned V2 C={tuned['tuned V2'][1]} (leave-one-out {tuned['tuned V2'][0]:.1f}).",
          "transfer V1 to V4: fitted on Memora dev only, applied unchanged; V3 and V4 use the model-read kind as the category."]
    open(os.path.join(OUT, "facts.md"), "w").write("\n".join(F) + "\n")
    print("\n".join(F))
    json.dump({"facts_test": {n: float(fact_ba(ftest, h).mean() * 100) for n, h in res["test"].items()}}, open(os.path.join(OUT, "summary_facts.json"), "w"), indent=1)




def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["dev", "test", "facts"])
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    drecs, dpairs = load("dev")
    ditems = [item(r) for r in drecs]
    dby = by_persona(ditems)
    choice_path = os.path.join(OUT, "dev_choice.json")

    if a.stage == "facts":
        run_facts(ditems, json.load(open(choice_path)))
        return
    if a.stage == "dev":
        # ---- model choice on dev: L2 strength by leave-one-persona-out, pooled pair balanced accuracy
        grid, holds_oop = {}, {}
        for v, (k, t) in VARIANTS.items():
            for C in CS:
                h = lopo(dby, k, t, C)
                grid[(v, C)] = float(E.ba(pair_ba(dpairs, h)))
                holds_oop[(v, C)] = h
        choice = {v: min([C for C in CS if grid[(v, C)] == max(grid[(v, c)] for c in CS)]) for v in VARIANTS}
        # extra variant: V2 on dev preference items only (age + text), probe-level balanced accuracy inside the preference stratum
        pref = lambda x: x["kind"] == "preference"
        pref_items = [x for x in ditems if pref(x)]
        pgrid = {}
        for C in CS:
            h = {}
            for p in sorted(dby):
                tr = [x for q in sorted(dby) if q != p for x in dby[q] if pref(x)]
                te = [x for x in dby[p] if pref(x)]
                h.update({x["id"]: bool(v >= 0.5) for x, v in zip(te, fit_predict(tr, te, False, True, C))})
            pgrid[C] = float(probe_ba(pref_items, h))
        pchoice = min(C for C in CS if pgrid[C] == max(pgrid.values()))
        json.dump({"C": choice, "C_pref_text": pchoice, "grid": {f"{v}|{C}": g for (v, C), g in grid.items()}, "pref_grid": {str(C): g for C, g in pgrid.items()}},
                  open(choice_path, "w"), indent=1)
        # ---- dev report at the chosen C
        rl = rules_lopo(dpairs, drecs)
        names = ["per_kind_lifetime"] + [f"{v}" for v in VARIANTS] + ["word_prior", "one_tuned_lifetime", "per_class_lifetime"]
        sc = {n: pair_ba(dpairs, rl[n]) for n in rl}
        for v in VARIANTS:
            sc[v] = pair_ba(dpairs, holds_oop[(v, choice[v])])
        ci_c, di_c = E.boot([sc[n] for n in names], dpairs, NB, SEED, "persona")
        ci_p, di_p = E.boot([sc[n] for n in names], dpairs, NB, SEED, "pair")
        L = ["# Run A, dev: learned age-and-text classifiers (generated by scripts/classifier_run.py --stage dev)", "",
             "Dev personas only; every score is out-of-persona (leave one dev persona out). Pairs: 1,687. Balanced accuracy %, persona-cluster 95% interval (2,000 resamples, seed 1768), then difference to the per-category cut-off with its pair-level interval.", "",
             "## L2 strength chosen on dev (pooled pair balanced accuracy, leave one persona out)", "",
             "| variant | " + " | ".join(f"C={c}" for c in CS) + " | chosen |", "|---|" + "---|" * (len(CS) + 1)]
        for v in VARIANTS:
            L.append(f"| {v} {NAMES[v]} | " + " | ".join(f"{grid[(v, c)]:.1f}" for c in CS) + f" | {choice[v]} |")
        L += ["", f"Preference-only text variant (age + text, fitted on dev preference items; probe-level balanced accuracy): " + ", ".join(f"C={c}: {pgrid[c]:.1f}" for c in CS) + f"; chosen {pchoice}.", "",
              "## Dev scores", "", "| row | balanced accuracy [persona-cluster 95%] | minus per-category cut-off [pair-level 95%] |", "|---|---|---|"]
        for i, n in enumerate(names):
            lab = {"per_kind_lifetime": "per-category age cut-off (rule)", "word_prior": "word prior (rule)", "one_tuned_lifetime": "one tuned age threshold (rule)", "per_class_lifetime": "per-class threshold (rule)"}.get(n, f"{n} {NAMES.get(n, '')}")
            L.append(f"| {lab} | {E.ba(sc[n]):.1f} {fmt_ci(ci_c[i])} | " + ("-" if i == 0 else fmt_d(E.ba(sc[n]) - E.ba(sc['per_kind_lifetime']), di_p[i - 1])) + " |")
        # preference stratum on dev
        L += ["", "## Preference stratum, dev (probe-level balanced accuracy, persona-cluster 95%)", "",
              f"{sum(x['cls'] == 'masked' for x in pref_items)} masked, {sum(x['cls'] == 'control' for x in pref_items)} controls.", "", "| row | balanced accuracy |", "|---|---|"]
        hmaps = {n: rl[n] for n in ("per_kind_lifetime", "word_prior", "one_tuned_lifetime", "per_class_lifetime")}
        for v in VARIANTS:
            hmaps[v] = holds_oop[(v, choice[v])]
        hp = {}
        for p in sorted(dby):
            tr = [x for q in sorted(dby) if q != p for x in dby[q] if pref(x)]
            te = [x for x in dby[p] if pref(x)]
            hp.update({x["id"]: bool(v >= 0.5) for x, v in zip(te, fit_predict(tr, te, False, True, pchoice))})
        hmaps["V2-pref"] = hp
        keys = list(hmaps)
        cis = probe_boot(pref_items, [hmaps[k] for k in keys])
        for k, ci in zip(keys, cis):
            L.append(f"| {k} | {probe_ba(pref_items, hmaps[k]):.1f} {fmt_ci(ci)} |")
        L += ["", "## Exploratory: pairs without a list-subcategory control, dev (chosen after reading dev; no refitting)", ""]
        L += diag_lines(dpairs, sc, names, {"per_kind_lifetime": "per-category age cut-off (rule)", "word_prior": "word prior (rule)", "one_tuned_lifetime": "one tuned age threshold (rule)", "per_class_lifetime": "per-class threshold (rule)"})
        pi_nl = [x for x in pref_items if not (x["cls"] == "control" and "list)" in x["text"])]
        L += ["", f"Preference stratum without list controls, dev: {sum(x['cls'] == 'masked' for x in pi_nl)} masked, {sum(x['cls'] == 'control' for x in pi_nl)} controls (probe-level).", "", "| row | balanced accuracy |", "|---|---|"]
        cis = probe_boot(pi_nl, [hmaps[k] for k in keys])
        for k, ci in zip(keys, cis):
            L.append(f"| {k} | {probe_ba(pi_nl, hmaps[k]):.1f} {fmt_ci(ci)} |")
        L += ["", "By gap band, dev, pair balanced accuracy: " + "; ".join(f"{n} " + ", ".join(f"{b} {x:.1f}" for b, x in bands(dpairs, sc[n]).items()) for n in ("V4", "per_kind_lifetime"))]
        open(os.path.join(OUT, "dev.md"), "w").write("\n".join(L) + "\n")
        print("\n".join(L))
        return

    # ------------------------------------------------------------------ test stage (frozen models, scored once)
    log = os.path.join(OUT, "test_touch.log")
    if os.path.exists(log):
        sys.exit("test already scored once; refusing (results/classifier/test_touch.log)")
    ch = json.load(open(choice_path))
    import datetime as dt
    open(log, "w").write(f"{dt.datetime.now().isoformat(timespec='seconds')} scored test once: V1 V2 V3 V4 (C {ch['C']}), V2-pref (C {ch['C_pref_text']}), "
                          "and the 32 hidden-update test facts; rule rows re-scored for pairing (same frozen rules as results/masked/test_memora.md)\n")
    trecs, tpairs = load("test")
    titems = [item(r) for r in trecs]
    rl = rules(dpairs, trecs)
    sc = {n: pair_ba(tpairs, rl[n]) for n in rl}
    hold = {}
    for v, (k, t) in VARIANTS.items():
        pr = fit_predict(ditems, titems, k, t, ch["C"][v])
        hold[v] = {x["id"]: bool(p >= 0.5) for x, p in zip(titems, pr)}
        sc[v] = pair_ba(tpairs, hold[v])
    chk = {n: round(float(E.ba(sc[n])), 1) for n in ("per_kind_lifetime", "word_prior", "one_tuned_lifetime", "per_class_lifetime")}
    print("rule rows re-scored (must equal results/masked/test_memora.md: 93.6, 72.9, 51.7, 63.9):", chk)
    assert chk == {"per_kind_lifetime": 93.6, "word_prior": 72.9, "one_tuned_lifetime": 51.7, "per_class_lifetime": 63.9}, chk
    L = ["# Run A, test: frozen learned classifiers on Memora test (generated by scripts/classifier_run.py --stage facts)", "",
         "Models fitted on the five dev personas with the L2 strength chosen on dev, then frozen. 1,700 test pairs. These test pairs were scored before for other rules (`results/masked/test_touch.log`, 19 Nov); the frozen models here were scored once (`results/classifier/test_touch.log`). Rule rows are the same frozen rules re-scored in the same pass so that differences are paired; their numbers equal `results/masked/test_memora.md`.", "",
         "| row | balanced accuracy [persona-cluster 95%] | minus per-category cut-off [pair-level 95%] |", "|---|---|---|"]
    order = ["per_kind_lifetime", "V1", "V2", "V3", "V4", "word_prior", "one_tuned_lifetime", "per_class_lifetime"]
    ci_c, _ = E.boot([sc[n] for n in order], tpairs, NB, SEED, "persona")
    ci_p, di_p = E.boot([sc[n] for n in order], tpairs, NB, SEED, "pair")
    lab = {"per_kind_lifetime": "per-category age cut-off (rule)", "word_prior": "word prior (rule)", "one_tuned_lifetime": "one tuned age threshold (rule)", "per_class_lifetime": "per-class threshold (rule)"}
    for i, n in enumerate(order):
        L.append(f"| {lab.get(n, n + ' ' + NAMES.get(n, ''))} | {E.ba(sc[n]):.1f} {fmt_ci(ci_c[i])} | " + ("-" if i == 0 else fmt_d(E.ba(sc[n]) - E.ba(sc['per_kind_lifetime']), di_p[i - 1])) + " |")
    L += ["", "Secondary contrasts (pair-level 95%):", ""]
    for a_, b_ in (("V4", "per_kind_lifetime"), ("V2", "word_prior"), ("V2", "V1"), ("V4", "V3"), ("V3", "per_kind_lifetime")):
        _, di = E.boot([sc[b_], sc[a_]], tpairs, NB, SEED, "pair")
        L.append(f"- {a_} minus {b_}: {fmt_d(E.ba(sc[a_]) - E.ba(sc[b_]), di[0])}")
    L += ["", "By gap band (pair balanced accuracy): " + "; ".join(f"{n}: " + ", ".join(f"{b} {x:.1f}" for b, x in bands(tpairs, sc[n]).items()) for n in ("V4", "per_kind_lifetime", "V2"))]
    L += ["", "## Exploratory: pairs without a list-subcategory control, test (chosen after reading dev; no refitting)", ""]
    L += diag_lines(tpairs, sc, order, lab)
    # preference stratum
    pref = lambda x: x["kind"] == "preference"
    pi = [x for x in titems if pref(x)]
    hm = {"per_kind_lifetime": rl["per_kind_lifetime"], "word_prior": rl["word_prior"], "one_tuned_lifetime": rl["one_tuned_lifetime"], "per_class_lifetime": rl["per_class_lifetime"]}
    hm.update({v: hold[v] for v in VARIANTS})
    tr = [x for x in ditems if pref(x)]
    hm["V2-pref"] = {x["id"]: bool(p >= 0.5) for x, p in zip(pi, fit_predict(tr, pi, False, True, ch["C_pref_text"]))}
    keys = list(hm)
    cis = probe_boot(pi, [hm[k] for k in keys])
    L += ["", "## Preference stratum, test (probe-level balanced accuracy, persona-cluster 95%)", "",
          f"{sum(x['cls'] == 'masked' for x in pi)} masked, {sum(x['cls'] == 'control' for x in pi)} controls. V2-pref is age + text fitted on dev preference items only.", "", "| row | balanced accuracy |", "|---|---|"]
    for k, ci in zip(keys, cis):
        L.append(f"| {k} | {probe_ba(pi, hm[k]):.1f} {fmt_ci(ci)} |")
    pi_nl = [x for x in pi if not (x["cls"] == "control" and "list)" in x["text"])]
    L += ["", f"Preference stratum without list controls, test: {sum(x['cls'] == 'masked' for x in pi_nl)} masked, {sum(x['cls'] == 'control' for x in pi_nl)} controls (probe-level).", "", "| row | balanced accuracy |", "|---|---|"]
    for k, ci in zip(keys, probe_boot(pi_nl, [hm[k] for k in keys])):
        L.append(f"| {k} | {probe_ba(pi_nl, hm[k]):.1f} {fmt_ci(ci)} |")
    open(os.path.join(OUT, "test.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))
    json.dump({"memora_test": {n: float(E.ba(sc[n])) for n in sc}, "pref_test": {k: float(probe_ba(pi, hm[k])) for k in keys}}, open(os.path.join(OUT, "summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
