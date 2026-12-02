"""Run C: the four-way table (C0, C3, lifetime only, both) on the Memora masked TEST pairs, with the reader.

Usage: .venv/bin/python -I -B scripts/test_four_way.py build   # export test histories, write end dates (fitted on dev) and configs; no model call
       bash scripts/run_test_four_way.sh                       # reader calls (course credit), background
       .venv/bin/python -I -B scripts/test_four_way.py score   # one scoring; refuses a second (results/test_four_way/test_touch.log)
Plan: LIFETIME_MEMORY_TEAM_HANDOFF.md. Lifetimes: per-kind (kind read by a model, replies in data/masked/replies/test_kind.jsonl) and
the UDS word prior, both fitted on all five dev personas. Variants: none (C0, C3), kind_model and word_prior (C0 + end = lifetime only, C3 + end = both).
"""
import datetime as dt, glob, json, math, os, re, sys

import numpy as np

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import export_harness as eh, masked_eval as E, masked_models as MM, predictors  # noqa: E402

OUT = os.path.join(ROOT, "results", "test_four_way")
NSH = 8
PER = ("weekly", "monthly", "quarterly")
VARIANTS = ["none", "kind_model", "word_prior"]


def recs_of(split):
    out = []
    for p in PER:
        out += [r for r in (json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", p + ".jsonl")) if l.strip()) if r["split"] == split]
    return out


def end_date(add_date, tau):
    if tau is None or math.isinf(tau):
        return None
    return (dt.datetime.fromisoformat(add_date) + dt.timedelta(days=max(float(tau), 0.0))).isoformat()


def build():
    os.makedirs(os.path.join(OUT, "hist"), exist_ok=True)
    memora = os.path.expanduser("~/work-data/11768/memora/data")
    allrecs = {p: [json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", p + ".jsonl")) if l.strip()] for p in PER}
    hists = []
    for p in PER:
        hs = eh.memora_histories(memora, p, "test", allrecs[p], structured=True)
        info = eh.write_set(os.path.join(OUT, f"memora_{p}_test.jsonl"), hs, {"set": f"memora/{p}", "split": "test", "sessions_format": "structured"})
        print(info["file"], info["histories"], "histories", info["questions"], "questions")
        hists += hs
    test = recs_of("test")
    dev_pairs = E.group_pairs(recs_of("dev"))
    items = [json.loads(l) for l in open(os.path.join(ROOT, "data", "processed", "items.jsonl"))]
    table, glob_b = predictors.lexical_table([it for it in items if it["split"] == "train"])
    kind_by_id = {}
    for l in open(os.path.join(ROOT, "data", "masked", "replies", "test_kind.jsonl")):
        row = json.loads(l)
        kind_by_id[row["id"].split("::", 1)[1]] = MM.parse_kind(row["text"])
    km = E.KindInferred(kind_by_id).fit(dev_pairs, None)
    wp = E.WordPrior(table, glob_b).fit(dev_pairs, None)
    ends = {"kind_model": {r["id"]: end_date(r["input"]["add_date"], km.tau_for(r["id"])) for r in test},
            "word_prior": {r["id"]: end_date(r["input"]["add_date"], wp.tau_days(r["input"])) for r in test}}
    statement = {r["id"]: r["input"]["statement"] for r in test}
    summary = {"test_records": len(test), "kind_unparsed": sum(kind_by_id.get(r["id"]) is None for r in test), "kind_lifetimes_days": {k: (None if math.isinf(v) else v) for k, v in km.taus.items()}, "word_prior_shift": wp.shift}
    for v in VARIANTS:
        shards = [[] for _ in range(NSH)]
        n_end = 0
        for i, h in enumerate(hists):
            h = json.loads(json.dumps(h))
            if v != "none":
                sessions = {s["id"]: s for s in h["sessions"]}
                for q in h["questions"]:
                    end = ends[v].get(q["id"])
                    if end is None:
                        continue
                    session = sessions[q["evidence_ids"][0]]
                    facts = json.loads(session["text"])["facts"]
                    hit = [f for f in facts if f["operation"] == "add" and f["value"] == statement[q["id"]]]
                    if len(hit) != 1:
                        raise SystemExit(f"{q['id']}: expected one add fact, found {len(hit)}")
                    hit[0]["valid_to"] = end
                    session["text"] = json.dumps({"facts": facts}, ensure_ascii=False)
                    n_end += 1
            shards[i % NSH].append(h)
        for k, sh in enumerate(shards):
            with open(os.path.join(OUT, "hist", f"{v}_{k}.jsonl"), "w") as fh:
                for h in sh:
                    fh.write(json.dumps(h, ensure_ascii=True) + "\n")
        summary[v] = {"facts_with_end_date": n_end, "histories": len(hists)}
        open(os.path.join(OUT, f"config_{v}.toml"), "w").write(
            f'extends = "{ROOT}/results/canvas_dev/base_common.toml"\n\n[experiment]\nconditions = ["C0", "C3"]\n\n[models.reader]\ncache_namespace = "test-four-way-{v}-v1"\n\n[models.reader.extra_body]\nreasoning_effort = "none"\n')
    json.dump(summary, open(os.path.join(OUT, "build_summary.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


def first_word(text):
    w = re.findall(r"[a-z]+", (text or "").lower())
    return w[0] if w and w[0] in ("yes", "no") else None


def score():
    log = os.path.join(OUT, "test_touch.log")
    if os.path.exists(log):
        sys.exit("test already scored once; refusing")
    open(log, "w").write(f"{dt.datetime.now().isoformat(timespec='seconds')} scored the Memora test four-way table once\n")
    recs = recs_of("test")
    pairs = E.group_pairs(recs)
    rows = {}
    for v in VARIANTS:
        for f in glob.glob(os.path.join(OUT, f"run_{v}_*", "results.jsonl")):
            for l in open(f):
                x = json.loads(l)
                rows[(v, x["condition"], x["question_id"])] = x
    names = [("none", "C0", "C0 (append-only, no end date)"), ("none", "C3", "Versioning only (C3)"),
             ("kind_model", "C0", "Lifetime only, per-kind (C0 + end date)"), ("kind_model", "C3", "Both, per-kind (C3 + end date)"),
             ("word_prior", "C0", "Lifetime only, word prior (C0 + end date)"), ("word_prior", "C3", "Both, word prior (C3 + end date)")]
    holds, bad, sc = {}, {}, {}
    for v, c, lab in names:
        h, b = {}, 0
        for r in recs:
            x = rows.get((v, c, r["id"]))
            w = first_word(x.get("prediction")) if x and x["status"] == "ok" else None
            b += w is None
            h[r["id"]] = (w == "yes") if w is not None else (not bool(r["gold"]["holds"]))
        holds[lab], bad[lab] = h, b
        sc[lab] = E.pair_scores(pairs, h)
    labs = [n[2] for n in names]
    ci_c, _ = E.boot([sc[l] for l in labs], pairs, 2000, 1768, "persona")
    L = ["# Run C: four-way table on Memora masked test pairs, with the reader (generated by scripts/test_four_way.py score)", "",
         f"{len(pairs)} test pairs, scored once. Reader DeepSeek V4 Flash, 2,048-token memory, the dev runs' settings. Lifetimes fitted on the five dev personas, frozen. Balanced accuracy %, persona-cluster 95% interval (5 personas); differences with pair-level 95% intervals. Unparsed or missing replies count as wrong.", "",
         "| condition | balanced accuracy | masked answered no | control answered yes | unparsed or missing | minus C0 | minus C3 |", "|---|---|---|---|---|---|---|"]
    out = {}
    for i, l in enumerate(labs):
        m_ok = 100 * np.mean([not holds[l][m["id"]] for m, _ in pairs]); c_ok = 100 * np.mean([holds[l][c["id"]] for _, c in pairs])
        d0 = d3 = "-"
        if i > 0:
            _, di = E.boot([sc[labs[0]], sc[l]], pairs, 2000, 1768, "pair"); d0 = f"{100 * (sc[l].mean() - sc[labs[0]].mean()):+.1f} [{di[0][0]:+.1f}, {di[0][1]:+.1f}]"
        if i > 1:
            _, di = E.boot([sc[labs[1]], sc[l]], pairs, 2000, 1768, "pair"); d3 = f"{100 * (sc[l].mean() - sc[labs[1]].mean()):+.1f} [{di[0][0]:+.1f}, {di[0][1]:+.1f}]"
        L.append(f"| {l} | {100 * sc[l].mean():.1f} [{ci_c[i][0]:.1f}, {ci_c[i][1]:.1f}] | {m_ok:.1f} | {c_ok:.1f} | {bad[l]} | {d0} | {d3} |")
        out[l] = {"ba": round(100 * sc[l].mean(), 1), "ci": [round(ci_c[i][0], 1), round(ci_c[i][1], 1)], "masked_no": round(m_ok, 1), "control_yes": round(c_ok, 1), "bad": bad[l]}
    L += ["", "Lifetime-only against its own base and both against C3 (the pre-stated comparisons), pair-level 95%:", ""]
    for src, a_, b_ in (("per-kind", labs[2], labs[0]), ("per-kind", labs[3], labs[1]), ("word prior", labs[4], labs[0]), ("word prior", labs[5], labs[1])):
        _, di = E.boot([sc[b_], sc[a_]], pairs, 2000, 1768, "pair")
        L.append(f"- {a_} minus {b_}: {100 * (sc[a_].mean() - sc[b_].mean()):+.1f} [{di[0][0]:+.1f}, {di[0][1]:+.1f}]")
    open(os.path.join(OUT, "test_four_way.md"), "w").write("\n".join(L) + "\n")
    json.dump(out, open(os.path.join(OUT, "test_four_way.json"), "w"), indent=1)
    print("\n".join(L))


if __name__ == "__main__":
    {"build": build, "score": score}[sys.argv[1]]()
