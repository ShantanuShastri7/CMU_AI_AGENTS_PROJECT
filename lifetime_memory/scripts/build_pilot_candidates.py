"""Candidate first-person statements for the rater pilot, by a stated seeded rule. Nothing is written by hand.

Usage: .venv/bin/python scripts/build_pilot_candidates.py [--lme ~/work-data/11768/lme/oracle.json]
Needs: data/processed/items.jsonl (UDS-Time, built by build_items.py) and LongMemEval oracle file:
  curl -sL -o ~/work-data/11768/lme/oracle.json \
    https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned/resolve/main/longmemeval_oracle.json
Writes data/pilot/candidates.jsonl (300 rows), data/pilot/pilot30.jsonl, data/pilot/selection.json.
Selection rule (all mechanical):
  UDS-Time (dev split only): statement has >=2 annotators, is a particular and non-hypothetical
    construct, the sentence has a whole-word I/me/my/we/us/our, no '?', 5-40 words. One predicate per
    sentence (seeded draw). 150 drawn without replacement.
  LongMemEval (oracle file: evidence sessions): sentences of user turns (split after . ! ? followed by
    a space), 5-40 words, a whole-word I/I'm/I've/I'll/I'd/my/me/we/our, ends with '.' or '!', no URL,
    digit-only/code characters ($ { } < > =) excluded, de-duplicated by lower-cased text, one sentence
    per question_id (seeded draw). 150 drawn without replacement.
  Pilot 30: 15 from each source, drawn from the 300 with the same seed. Order shuffled by seed.
"""
import argparse, hashlib, json, os, random, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SEED = 1768
N_PER_SOURCE, N_PILOT_PER_SOURCE = 150, 15
UDS_FP = {"i", "me", "my", "we", "us", "our"}
LME_FP = re.compile(r"\b(I|I'm|I've|I'll|I'd|my|me|we|our)\b", re.I)


def uds_pool(items):
    by = {}
    for it in items:
        if it["split"] != "dev" or len(it["labels"]) < 2 or not it["construct"]:
            continue
        s = it["sentence"]
        w = s.split(" ")
        if "?" in s or not 5 <= len(w) <= 40 or not UDS_FP & set(x.lower() for x in w):
            continue
        by.setdefault(s, []).append(it)
    rng = random.Random(SEED)
    out = []
    for s in sorted(by):
        it = rng.choice(sorted(by[s], key=lambda x: x["id"]))
        out.append(it)
    return out


def lme_pool(data):
    seen, by_q = set(), {}
    for q in data:
        for ses in q["haystack_sessions"]:
            for t in ses:
                if t["role"] != "user":
                    continue
                for s in re.split(r"(?<=[.!?])\s+", t["content"].replace("\n", " ").strip()):
                    n = len(s.split())
                    if not 5 <= n <= 40 or not s.endswith((".", "!")) or "?" in s:
                        continue
                    if re.search(r"https?://|[${}<>=]", s) or not LME_FP.search(s):
                        continue
                    k = s.lower()
                    if k in seen:
                        continue
                    seen.add(k)
                    by_q.setdefault(q["question_id"], []).append(s)
    rng = random.Random(SEED + 1)
    out = []
    for qid in sorted(by_q):
        out.append({"question_id": qid, "sentence": rng.choice(sorted(by_q[qid]))})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lme", default=os.path.expanduser("~/work-data/11768/lme/oracle.json"))
    a = ap.parse_args()
    items = [json.loads(l) for l in open(os.path.join(ROOT, "data/processed/items.jsonl"))]
    up, lp = uds_pool(items), lme_pool(json.load(open(a.lme)))
    rng = random.Random(SEED + 2)
    u = rng.sample(up, N_PER_SOURCE)
    l = rng.sample(lp, N_PER_SOURCE)
    cands = []
    for it in u:
        cands.append({"cid": "u-" + it["id"], "source": "UDS-Time dev (EWT sentence)", "licence": "CC BY-SA 4.0",
                      "sentence": it["sentence"], "target": it["predicate"],
                      "uds_labels": it["labels"]})
    for it in l:
        cands.append({"cid": "l-" + it["question_id"], "source": "LongMemEval oracle (user turn)",
                      "licence": "MIT", "sentence": it["sentence"], "target": "", "uds_labels": None})
    r2 = random.Random(SEED + 3)
    pu = r2.sample([c for c in cands if c["cid"][0] == "u"], N_PILOT_PER_SOURCE)
    pl = r2.sample([c for c in cands if c["cid"][0] == "l"], N_PILOT_PER_SOURCE)
    pilot = pu + pl
    r2.shuffle(pilot)
    for i, c in enumerate(pilot, 1):
        c["pilot_id"] = f"P{i:02d}"
    d = os.path.join(ROOT, "data", "pilot")
    os.makedirs(d, exist_ok=True)
    pids = {c["cid"] for c in pilot}
    with open(os.path.join(d, "candidates.jsonl"), "w") as f:
        for c in cands:
            f.write(json.dumps(dict(c, in_pilot=c["cid"] in pids), ensure_ascii=False) + "\n")
    with open(os.path.join(d, "pilot30.jsonl"), "w") as f:
        for c in sorted(pilot, key=lambda c: c["pilot_id"]):
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    sel = {"seed": SEED, "pool_uds": len(up), "pool_lme": len(lp), "n_candidates": len(cands),
           "n_pilot": len(pilot), "lme_sha256": hashlib.sha256(open(a.lme, "rb").read()).hexdigest()}
    json.dump(sel, open(os.path.join(d, "selection.json"), "w"), indent=1)
    print(sel)


if __name__ == "__main__":
    main()
