"""Step 2 build: arms and end-date variants for the harness (no reader call, one cheap model call per new fact statement).

Usage: .venv/bin/python -I -B scripts/transfer_step2_build.py --env-file <env file>
Inputs: results/transfer/extract/shard_*.jsonl (44 full histories, our extractor), results/lme_ours/extract (40-history pilot),
the teammate's review.csv and probes.jsonl (read-only, git show), results/transfer/step1.json (tuned age threshold).
Outputs under results/transfer/hist/: <set>_<variant>.jsonl with set in {cbt, pilot} and variant in
none, wp_hard, wp_soft, kind_hard, kind_soft, tuned_hard, tuned_soft. Session ids are made opaque (the harness's own
function) so that the reader cannot see the evidence marker "answer_*" in a fact's source id.
cbt arms: stated = full history; hidden = the later evidence sessions dropped; still_true = full history, question date
one minute before the first dropped session. Hard = valid_to set to session date + lifetime; soft = the predicted end date is
written after the fact's value and the status is left alone. Lifetimes: word prior (extractor head verb, UDS table, Memora
shift), per-kind (kind read by the model, Memora lifetimes), one tuned lifetime (step 1's dev threshold).
"""
import argparse, csv, datetime as dt, glob, io, json, math, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from threading import local

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
sys.path.insert(0, os.path.expanduser("~/work-data/11768/teammate-repo"))
from memory_canvas.api import Cache, Client, content  # noqa: E402
from memory_canvas.config import load_config, load_env, resolve_model  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402
from vh import buckets, masked_models as MM  # noqa: E402
import transfer_step1 as T1  # noqa: E402

D = os.path.join(ROOT, "results", "transfer")
PILOT = os.path.join(ROOT, "results", "lme_ours")
VARIANTS = ["none", "wp_hard", "wp_soft", "kind_hard", "kind_soft", "tuned_hard", "tuned_soft"]


def opaque_session_id(sid):
    """Our own hash of a session id (the teammate's branch has a similar function; main does not), so "answer_*" is not visible."""
    import hashlib
    return "s" + hashlib.sha256(("lme-session|" + str(sid)).encode()).hexdigest()[:12]


def statement(f):
    return f"The user's {f['attribute'].replace('_', ' ')}: {f['value']}"


def load_extract(d):
    by = {}
    for p in glob.glob(os.path.join(d, "extract", "shard_*.jsonl")):
        for l in open(p):
            if l.strip():
                h = json.loads(l)
                by[h["id"]] = h
    return by


def kinds_for(statements, env_file):
    """Statement -> kind (model-read), cached; reuses the pilot's kinds.jsonl first."""
    known = {}
    kp = os.path.join(PILOT, "kinds.jsonl")
    if os.path.exists(kp):
        for l in open(kp):
            r = json.loads(l)
            known[r["statement"]] = r["kind"]
    todo = sorted(s for s in statements if s not in known)
    print(len(statements), "statements,", len(todo), "new kind calls", flush=True)
    if todo:
        load_env(os.path.join(ROOT, env_file))
        cfg = load_config(os.path.join(PILOT, "config_extract.toml"))
        st = dict(resolve_model(cfg, "reader")); st["max_tokens"] = 8
        tl, clients = local(), []

        def ask(s):
            if not hasattr(tl, "c"):
                tl.c = Client(Cache(os.path.join(D, f"cache_kind_{len(clients)}.sqlite")), TokenCounter(None), cfg.get("budget"))
                clients.append(tl.c)
            try:
                return s, MM.parse_kind(content(tl.c.complete(st, [{"role": "user", "content": MM.kind_prompt({"statement": s})}], role="reader")))
            except Exception:
                return s, None
        with ThreadPoolExecutor(16) as ex:
            known.update(dict(ex.map(ask, todo)))
        usd = sum(c.physical_usage.input_tokens * 0.07e-6 + c.physical_usage.output_tokens * 0.14e-6 for c in clients)
        with open(os.path.join(D, "spend_step2_kind.jsonl"), "a") as fh:
            fh.write(json.dumps({"step": "step2 kind calls", "n": len(todo), "usd": round(usd, 5)}) + "\n")
    return known


def with_end(h, tau_fn, soft):
    """Copy of a history whose facts carry an end date from tau_fn(fact) days after the session date."""
    h2 = json.loads(json.dumps(h))
    for s in h2["sessions"]:
        facts = json.loads(s["text"])["facts"]
        start = dt.datetime.fromisoformat(s["observed_at"])
        for f in facts:
            tau = tau_fn(f)
            if tau is None or math.isinf(tau):
                continue
            end = start + dt.timedelta(days=max(float(tau), 1e-3))
            if soft:
                f["value"] = f"{f['value']} (predicted to end about {end.date().isoformat()})"
            else:
                f["valid_to"] = end.isoformat()
        s["text"] = json.dumps({"facts": facts}, ensure_ascii=True)
    return h2


def opaque(h):
    h = json.loads(json.dumps(h))
    seen = {}
    for s in h["sessions"]:  # a few LongMemEval histories repeat a filler session id; later copies get a counter so ids stay unique
        n = seen.get(s["id"], 0)
        seen[s["id"]] = n + 1
        s["id"] = opaque_session_id(s["id"] if n == 0 else f'{s["id"]}#{n}')
    for q in h["questions"]:
        q["evidence_ids"] = [opaque_session_id(i) for i in q.get("evidence_ids", [])]
    return h


def cbt_arms(h, info, probes):
    """The three arms of one fact from its full extracted history."""
    pid = h["questions"][0]["id"]
    removed = set(info["removed"])
    out = {}
    for arm in ("stated", "hidden", "still_true"):
        a = json.loads(json.dumps(h))
        a["id"] = f"{h['id']}-{arm}"
        q = a["questions"][0]
        q["id"] = f"{pid}@{arm}"
        if arm == "hidden":
            a["sessions"] = [s for s in a["sessions"] if s["id"] not in removed]
        if arm == "still_true":
            q["date"] = info["still_true"]
        pr = probes[q["id"]]
        q["answers"] = pr["new_answers"] if arm == "stated" else pr["old_answers"]
        q["stale_answers"] = []
        out[arm] = a
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--env-file", required=True)
    a = ap.parse_args()
    os.makedirs(os.path.join(D, "hist"), exist_ok=True)
    rows = {r["probe_id"]: r for r in csv.DictReader(io.StringIO(T1.git_show("data/cbt/silent_expiration/review.csv"))) if r["keep"].strip().lower() == "yes"}
    probes = {}
    for l in T1.git_show("data/cbt/silent_expiration/probes.jsonl").splitlines():
        if l.strip():
            r = json.loads(l)
            probes[r["question_id"]] = r
    cbt = load_extract(D)
    assert len(cbt) == 44, len(cbt)
    order = [json.loads(l)["id"] for l in open(os.path.join(PILOT, "lme_pilot.jsonl"))]
    pil_all = load_extract(PILOT)
    pilot = [pil_all[i] for i in order if i in pil_all]
    info = {}
    for h in cbt.values():
        pid = h["questions"][0]["id"]
        r = rows[pid]
        info[pid] = {"removed": r["removed_session_ids"].split(" | ") if " | " in r["removed_session_ids"] else [x for x in r["removed_session_ids"].replace(",", " ").split() if x],
                     "still_true": r["still_true_question_date"]}
        assert info[pid]["removed"], pid
        have = {s["id"] for s in h["sessions"]}
        assert set(info[pid]["removed"]) <= have, (pid, info[pid]["removed"])
    stm = {statement(f) for hs in (cbt.values(), pilot) for h in hs for s in h["sessions"] for f in json.loads(s["text"])["facts"]}
    kinds = kinds_for(stm, a.env_file)
    table, glob_b, shift, taus = T1.memora_fits()
    thr = json.load(open(os.path.join(D, "step1.json")))["threshold_days"]

    def tau_wp(f):
        return buckets.point(table.get(f.get("head", ""), glob_b)) / buckets.DAY * math.exp(shift)

    def tau_kind(f):
        k = kinds.get(statement(f))
        return float(taus.get(k, math.inf)) if k else math.inf

    def tau_tuned(f):
        return thr
    taufn = {"wp": tau_wp, "kind": tau_kind, "tuned": tau_tuned}
    sets = {"cbt": [x for h in cbt.values() for x in cbt_arms(h, info[h["questions"][0]["id"]], probes).values()], "pilot": pilot}
    summ = {}
    for name, hs in sets.items():
        for v in VARIANTS:
            out = []
            for h in hs:
                if v == "none":
                    g = h
                else:
                    src, form = v.split("_")
                    g = with_end(h, taufn[src], form == "soft")
                out.append(opaque(g))
            with open(os.path.join(D, "hist", f"{name}_{v}.jsonl"), "w") as fh:
                for g in out:
                    fh.write(json.dumps(g, ensure_ascii=True) + "\n")
            if v != "none":
                tot = ended = 0
                for g in out:
                    qd = g["questions"][0]["date"]
                    for s in g["sessions"]:
                        for f in json.loads(s["text"])["facts"]:
                            tot += 1
                            ended += bool(f.get("valid_to") and f["valid_to"] < qd) if v.endswith("hard") else 0
                summ[f"{name}_{v}"] = {"facts": tot, "ended_before_question": ended}
    json.dump({"threshold_days": thr, "kinds_in_set": {str(k): sum(1 for s in stm if kinds.get(s) == k) for k in set(kinds.values())}, "summary": summ}, open(os.path.join(D, "build_summary.json"), "w"), indent=1)
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
