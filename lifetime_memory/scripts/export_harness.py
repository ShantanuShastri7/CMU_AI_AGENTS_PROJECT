"""Write the masked Memora/LongMemEval sets and the UDS-Time stream in the shared harness's history format.

Usage: .venv/bin/python scripts/export_harness.py [--out data/export] [--splits dev test]
       [--periods weekly monthly quarterly] [--memora-root DIR] [--lme FILE] [--no-lme] [--no-uds]
       [--uds-seed 0] [--p-announce 0.0] [--n-probes 4]
Reads data/masked/*.jsonl (built by scripts/build_masked.py), the Memora folder, the cleaned LongMemEval-S file
and data/processed/items.jsonl. Writes <out>/<set>_<split>.jsonl plus a .manifest.json beside each. No model call.
Load one file with the harness's load_histories(path). Quarterly files are large (every probe carries its own history).
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import export_harness as eh, stream  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


def read_jsonl(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "export"))
    ap.add_argument("--splits", nargs="+", default=["dev", "test"])
    ap.add_argument("--periods", nargs="+", default=["weekly", "monthly", "quarterly"])
    ap.add_argument("--memora-root", default=os.path.expanduser("~/work-data/11768/memora/data"))
    ap.add_argument("--lme", default=os.path.expanduser("~/work-data/11768/lme/longmemeval_s_cleaned.json"))
    ap.add_argument("--no-lme", action="store_true")
    ap.add_argument("--no-uds", action="store_true")
    ap.add_argument("--items", default=os.path.join(ROOT, "data", "processed", "items.jsonl"))
    ap.add_argument("--uds-seed", type=int, default=0)
    ap.add_argument("--p-announce", type=float, default=0.0)
    ap.add_argument("--p-remention", type=float, default=0.3)
    ap.add_argument("--n-probes", type=int, default=4)
    a = ap.parse_args()
    infos = []
    for per in a.periods:
        recs = read_jsonl(os.path.join(ROOT, "data", "masked", f"{per}.jsonl"))
        for sp in a.splits:
            hs = eh.memora_histories(a.memora_root, per, sp, recs)
            infos.append(eh.write_set(os.path.join(a.out, f"memora_{per}_{sp}.jsonl"), hs, {"set": f"memora/{per}", "split": sp}))
    if not a.no_lme:
        data = json.load(open(a.lme))
        recs = read_jsonl(os.path.join(ROOT, "data", "masked", "lme.jsonl"))
        for sp in a.splits:
            infos.append(eh.write_set(os.path.join(a.out, f"lme_{sp}.jsonl"), eh.lme_histories(data, sp, recs), {"set": "lme", "split": sp}))
    if not a.no_uds:
        items = read_jsonl(a.items)
        cfg = stream.StreamConfig(seed=a.uds_seed, p_announce=a.p_announce, p_remention=a.p_remention, n_probes=a.n_probes)
        for sp in a.splits:
            sub = [it for it in items if it["split"] == sp]
            infos.append(eh.write_set(os.path.join(a.out, f"uds_time_{sp}.jsonl"), eh.uds_histories(sub, cfg),
                                      {"set": "uds-time", "split": sp, "seed": a.uds_seed, "p_announce": a.p_announce,
                                       "p_remention": a.p_remention, "n_probes": a.n_probes}))
    for i in infos:
        print(f"{i['file']}: {i['histories']} histories, {i['questions']} questions ({i['masked_questions']} answer no), {i['sessions']} sessions")


if __name__ == "__main__":
    main()
