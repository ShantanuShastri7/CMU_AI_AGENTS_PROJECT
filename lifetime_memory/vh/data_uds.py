"""Load UDS-Time duration labels and attach the English Web Treebank text.

Input:  data/raw/uds_time/time.json (UDS 2.0 raw sentence-level time annotations)
        data/raw/ud_ewt/UD_English-EWT-r1.2/en-ud-{train,dev,test}.conllu
Output: one dict per annotated predicate:
        id, split, sentence (tokens joined by spaces), predicate (the word),
        token_index (1-based), lemma, labels (list of bucket indices, one per annotator)
Sentence ids look like "ewt-dev-17": the 17th sentence of the dev file.
Predicate ids end in "-pred-<k>": the k-th token of that sentence.
"""
import json
import os

from . import buckets

RAW = os.path.join(os.path.dirname(__file__), "..", "data", "raw")


def _read_conllu(path):
    sents, cur = [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                if cur:
                    sents.append(cur)
                    cur = []
                continue
            if line.startswith("#"):
                continue
            cols = line.split("\t")
            if "-" in cols[0] or "." in cols[0]:  # multi-word or empty tokens
                continue
            cur.append(cols)
    if cur:
        sents.append(cur)
    return sents


def _majority(votes):
    if not votes:
        return None
    ones = sum(votes)
    if 2 * ones == len(votes):
        return None
    return 1 if 2 * ones > len(votes) else 0


def load_genericity(raw_dir=RAW):
    """Predicate id -> {dynamic, particular, hypothetical} majority votes."""
    path = os.path.join(raw_dir, "uds_time", "genericity.json")
    if not os.path.exists(path):
        return {}
    data = json.load(open(path))["data"]
    out = {}
    for preds in data.values():
        for pid, v in preds.items():
            g = v.get("genericity", {})
            if "pred-dynamic" not in g:
                continue
            out[pid] = {k: _majority(list(g.get("pred-" + k, {}).get("value", {}).values()))
                        for k in ("dynamic", "particular", "hypothetical")}
    return out


def load(raw_dir=RAW):
    gen = load_genericity(raw_dir)
    ewt = {}
    for sp in ("train", "dev", "test"):
        ewt[sp] = _read_conllu(os.path.join(
            raw_dir, "ud_ewt", "UD_English-EWT-r1.2", f"en-ud-{sp}.conllu"))
    data = json.load(open(os.path.join(raw_dir, "uds_time", "time.json")))["data"]
    items = []
    for sid in sorted(data, key=lambda s: (s.split("-")[1], int(s.split("-")[2]))):
        _, sp, n = sid.split("-")
        toks = ewt[sp][int(n) - 1]
        for pid in sorted(data[sid], key=lambda p: int(p.split("-")[-1])):
            k = int(pid.split("-")[-1])
            tok = toks[k - 1]
            vals = data[sid][pid]["time"]["duration"]["value"]
            labels = [buckets.INDEX[vals[a]] for a in sorted(vals)]
            items.append({
                "id": pid,
                "split": sp,
                "sentence": " ".join(t[1] for t in toks),
                "predicate": tok[1],
                "token_index": k,
                "lemma": tok[2].lower(),
                "labels": labels,
                **_gen_fields(gen.get(pid)),
            })
    return items


def _gen_fields(g):
    g = g or {"dynamic": None, "particular": None, "hypothetical": None}
    return dict(g, construct=(g["dynamic"] == 0 and g["particular"] == 1
                              and g["hypothetical"] == 0))
