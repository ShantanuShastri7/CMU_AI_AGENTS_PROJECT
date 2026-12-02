"""Run D head-verb step: a model reads the head verb of each fact's source quote; the frozen UDS-Time word prior turns it into a lifetime.

Usage: OPENAI_MODEL=deepseek/deepseek-v4-flash-0731 .venv/bin/python -I -B scripts/run_d_headverb.py gate|read --env-file <env>
gate: 30 seeded set facts, prints quote and head verb for a manual check (threshold 24/30, declared in LIFETIME_MEMORY_TEAM_HANDOFF.md).
read: every unique quote of the set and add facts in the 50 saved stores of the report owner's LongMemEval test run; replies cached on disk.
Prompt, batch size 15, quote cap 300 characters: fixed before any run. Reader settings come from the report owner's configs/research_all.toml.
"""
import argparse, glob, hashlib, json, os, random, sys, concurrent.futures as cf

sys.dont_write_bytecode = True
FINAL = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # repo root (holds memory_canvas, configs, data, runs)
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, FINAL)
from memory_canvas.api import Cache, Client, content  # noqa: E402
from memory_canvas.config import load_config, load_env, resolve_model  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402

OUT = os.path.join(ROOT, "results", "run_d")
BATCH, CAP, SEED = 15, 300, 1768
PROMPT = ('You read short statements about a person. For each statement, return its head verb: the main verb that says what '
          'happens or what state holds, as a lowercase base form (lemma). Examples: "lives" gives "live"; "was promoted" gives '
          '"promote"; "has been working" gives "work". If the only verb is a form of "be", return "be". '
          'Return only a JSON list of strings, one per statement, in the same order as the statements.')


def stores():
    for p in sorted(glob.glob(os.path.join(FINAL, "runs/research-sail-v7/test-lme/stores/*.json"))):
        if not p.endswith(".audit.json"):
            yield json.load(open(p))


def quotes(ops):
    seen = {}
    for s in stores():
        for f in s["facts"]:
            if f["record_type"] == "fact" and f["operation"] in ops:
                seen.setdefault(f["quote"][:CAP], None)
    return sorted(seen)


def reader():
    config = load_config(os.path.join(FINAL, "configs/research_all.toml"))
    return config, resolve_model(config, "reader")


def read_batch(client, settings, batch):
    msg = [{"role": "system", "content": PROMPT}, {"role": "user", "content": json.dumps(batch, ensure_ascii=False)}]
    try:
        c = client.complete(settings, msg, role="reader")
        text = content(c).strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        v = json.loads(text)
        if isinstance(v, list) and len(v) == len(batch) and all(isinstance(x, str) for x in v):
            return [x.strip().lower() for x in v]
    except Exception:
        pass
    return [None] * len(batch)


def run(qs, workers=24):
    config, settings = reader()
    os.makedirs(OUT, exist_ok=True)
    client = Client(Cache(os.path.join(OUT, "headverb_cache.sqlite")), TokenCounter(), {"max_api_attempts": 100000, "max_reserved_tokens": 100000000})
    batches = [qs[i:i + BATCH] for i in range(0, len(qs), BATCH)]
    with cf.ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(lambda b: read_batch(client, settings, b), batches))
    out = {}
    for b, r in zip(batches, res):
        out.update(dict(zip(b, r)))
    return out, client


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["gate", "read"])
    ap.add_argument("--env-file", required=True)
    a = ap.parse_args()
    load_env(a.env_file)
    if a.stage == "gate":
        sets = quotes(("set",))
        sample = random.Random(SEED).sample(sets, 30)
        out, client = run(sample, workers=2)
        rows = [{"quote": q, "head_verb": out[q]} for q in sample]
        json.dump(rows, open(os.path.join(OUT, "gate_sample.json"), "w"), indent=1, ensure_ascii=False)
        for i, r in enumerate(rows, 1):
            print(i, repr(r["head_verb"]), "|", r["quote"][:200].replace("\n", " "))
        print("usage", client.physical_usage)
    else:
        qs = quotes(("set", "add"))
        print("unique quotes", len(qs), "batches", -(-len(qs) // BATCH), flush=True)
        out, client = run(qs)
        json.dump(out, open(os.path.join(OUT, "headverbs.json"), "w"), ensure_ascii=False)
        print("read", len(out), "unreadable", sum(v is None for v in out.values()), "usage", client.physical_usage)


if __name__ == "__main__":
    main()
