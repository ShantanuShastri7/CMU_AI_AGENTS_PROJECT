"""Step 3: the four-way table on Memora masked dev pairs, plus the age-and-category classifier baselines.

Usage: .venv/bin/python -I -B scripts/transfer_step3.py build            # sample pairs, write subset files and the config
       scripts/run_transfer_step3.sh                                      # runs C0 + end date (lifetime only) on the sample
       .venv/bin/python -I -B scripts/transfer_step3.py score             # writes results/transfer/step3.md and step3.json
Dev split only (never test). Sample: 800 of the 1,687 dev pairs, seeded (1768), for the two lifetime sources (per-kind with kind read by a model,
word prior). Conditions: C0 (append-only, no end date), versioning only = C3, lifetime only = C0 with the end date in the fact's
valid_to field (no status label), both = C3 with the end date (existing runs). All four are scored on the same 800 pairs.
Classifier baselines need no reader: one tuned age threshold and a per-category threshold (the benchmark's own category,
Memora's `kind` field), each fitted on four personas and applied to the fifth, scored on all 1,687 pairs and on the 800.
"""
import collections, glob, json, os, random, re, sys

import numpy as np

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import masked_eval as E  # noqa: E402

D = os.path.join(ROOT, "results", "transfer")
CD = os.path.join(ROOT, "results", "canvas_dev")
SOURCES = ["kind_model", "word_prior"]
N = 800


def dev_recs():
    recs = []
    for per in ("weekly", "monthly", "quarterly"):
        recs += [r for r in (json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", f"{per}.jsonl"))) if r["split"] == "dev"]
    return recs


def sample_pairs(pairs):
    idx = sorted(random.Random(1768).sample(range(len(pairs)), N))
    return idx


def build():
    pairs = E.group_pairs(dev_recs())
    idx = sample_pairs(pairs)
    keep = {r["id"] for i in idx for r in pairs[i]}
    json.dump(sorted(keep), open(os.path.join(D, "step3_sample_ids.json"), "w"))
    for src in SOURCES:
        os.makedirs(os.path.join(D, "mem_life", src), exist_ok=True)
        n = 0
        for p in glob.glob(os.path.join(CD, "life", src, "*.jsonl")):
            out = []
            for l in open(p):
                h = json.loads(l)
                h["questions"] = [q for q in h["questions"] if q["id"] in keep]
                if h["questions"]:
                    out.append(h)
                    n += len(h["questions"])
            with open(os.path.join(D, "mem_life", src, os.path.basename(p)), "w") as fh:
                for h in out:
                    fh.write(json.dumps(h, ensure_ascii=True) + "\n")
        print(src, n, "questions")
        open(os.path.join(D, f"config_c0life_{src}.toml"), "w").write(
            f'extends = "{CD}/base_common.toml"\n\n[experiment]\nconditions = ["C0"]\n\n[models.reader]\ncache_namespace = "transfer-c0life-{src}-v1"\n\n[models.reader.extra_body]\nreasoning_effort = "none"\n')


def first_word(text):
    w = re.findall(r"[a-z]+", (text or "").lower())
    return w[0] if w and w[0] in ("yes", "no") else None


def holds_from(recs, got):
    out, bad = {}, 0
    for r in recs:
        x = got.get(r["id"])
        w = first_word(x.get("prediction")) if x and x.get("status") == "ok" else None
        bad += w is None
        gold = bool(r["gold"]["holds"])
        out[r["id"]] = (w == "yes") if w is not None else (not gold)
    return out, bad


def rows_of(pattern):
    rows = collections.defaultdict(dict)
    for f in sorted(glob.glob(pattern)):
        for l in open(f):
            x = json.loads(l)
            rows[x["condition"]][x["question_id"]] = x
    return rows


def score():
    recs = dev_recs()
    pairs_all = E.group_pairs(recs)
    idx = sample_pairs(pairs_all)
    pairs = [pairs_all[i] for i in idx]
    sub = [r for p in pairs for r in p]
    base = rows_of(os.path.join(CD, "run_canvas_*", "results.jsonl"))
    if not base.get("C0"):
        base = rows_of(os.path.join(CD, "run_*", "results.jsonl"))
    conds, bad = {}, {}
    for name in ("C0", "C3"):
        conds[name], bad[name] = holds_from(sub, base[name])
    for src in SOURCES:
        life = {}
        for f in glob.glob(os.path.join(CD, f"run_life_{src}_*", "results.jsonl")):
            for l in open(f):
                x = json.loads(l)
                life[x["question_id"]] = x
        conds[f"both: C3 + end ({src})"], bad[f"both: C3 + end ({src})"] = holds_from(sub, life)
        c0 = {}
        for f in glob.glob(os.path.join(D, f"run_c0life_{src}_*", "results.jsonl")):
            for l in open(f):
                x = json.loads(l)
                c0[x["question_id"]] = x
        if c0:
            conds[f"lifetime only: C0 + end ({src})"], bad[f"lifetime only: C0 + end ({src})"] = holds_from(sub, c0)
    names = list(conds)
    scs = {n: E.pair_scores(pairs, conds[n]) for n in names}
    ci, _ = E.boot([scs[n] for n in names], pairs)
    lab = {"C0": "C0 (append-only, no end date)", "C3": "versioning only (C3)"}
    lines = ["# Four-way table, Memora masked dev pairs (provisional reader DeepSeek V4 Flash)", "",
             f"{len(pairs)} of {len(pairs_all)} dev pairs, a seeded sample (seed 1768), the same pairs for every row. Balanced accuracy %, persona-cluster 95% interval (5 clusters).", "",
             "| condition | balanced accuracy | masked answered no | control answered yes | unparsed or missing | difference to C0 | difference to C3 |", "|---|---|---|---|---|---|---|"]
    res = {}
    for i, n in enumerate(names):
        m_ok = 100 * np.mean([not conds[n][m["id"]] for m, _ in pairs]); c_ok = 100 * np.mean([conds[n][c["id"]] for _, c in pairs])
        d0 = d3 = "-"
        if n != "C0":
            _, di = E.boot([scs["C0"], scs[n]], pairs); d0 = f"{100*(scs[n].mean()-scs['C0'].mean()):+.1f} [{di[0][0]:+.1f}, {di[0][1]:+.1f}]"
        if n not in ("C0", "C3"):
            _, di = E.boot([scs["C3"], scs[n]], pairs); d3 = f"{100*(scs[n].mean()-scs['C3'].mean()):+.1f} [{di[0][0]:+.1f}, {di[0][1]:+.1f}]"
        lines.append(f"| {lab.get(n, n)} | {100*scs[n].mean():.1f} [{ci[i][0]:.1f}, {ci[i][1]:.1f}] | {m_ok:.1f} | {c_ok:.1f} | {bad[n]} | {d0} | {d3} |")
        res[n] = {"ba": round(100 * scs[n].mean(), 1), "ci": [round(ci[i][0], 1), round(ci[i][1], 1)], "masked_no": round(m_ok, 1), "control_yes": round(c_ok, 1), "bad": bad[n], "d_c0": d0, "d_c3": d3}
    # classifier baselines (no reader): fitted on four personas, applied to the fifth
    ctx = E.Ctx()
    lines += ["", "## Age and category classifier baselines (no reader; leave-one-persona-out)", "",
              "| rule | pairs | balanced accuracy | persona-cluster 95% |", "|---|---|---|---|"]
    clf = {}
    for label, pred in (("one tuned age threshold", E.Fixed()), ("per-category age threshold (Memora's category)", E.ByKey("kind")), ("per-class age threshold (activity/preference/goal)", E.ByKey("cls"))):
        for pname, pp in (("all dev", pairs_all), (f"the {len(pairs)}-pair sample", pairs)):
            m = E.lopo_predictions(pred, pp, ctx)
            s = E.pair_scores(pp, m)
            c, _ = E.boot([s], pp)
            lines.append(f"| {label} | {pname} ({len(pp)}) | {100*s.mean():.1f} | [{c[0][0]:.1f}, {c[0][1]:.1f}] |")
            clf[f"{label} | {pname}"] = round(100 * s.mean(), 1)
    lines += ["", "Split: five dev personas, each held out once. Where the category lifetimes were estimated: on the other four personas' dev pairs, never on test. "
              "The reader rows use lifetimes fitted the same way (per-kind) or the UDS-Time word prior with a shift fitted on dev personas (word prior)."]
    open(os.path.join(D, "step3.md"), "w").write("\n".join(lines) + "\n")
    json.dump({"rows": res, "classifiers": clf}, open(os.path.join(D, "step3.json"), "w"), indent=1)
    print("\n".join(lines))


if __name__ == "__main__":
    {"build": build, "score": score}[sys.argv[1]]()
