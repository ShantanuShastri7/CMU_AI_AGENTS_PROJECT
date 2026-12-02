"""Write the Memora dev sets with fact-list sessions, for the harness's `structured` extraction path.

Usage: .venv/bin/python -I -B scripts/export_structured_dev.py [--out data/export_structured]
Same histories and questions as data/export/memora_<period>_dev.jsonl; only the session text differs (a JSON fact
list built from our own add/update/delete rules). No model call. Dev only.
"""
import argparse, json, os, sys

sys.dont_write_bytecode = True
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from vh import export_harness as eh  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "export_structured"))
    ap.add_argument("--memora-root", default=os.path.expanduser("~/work-data/11768/memora/data"))
    a = ap.parse_args()
    for per in ("weekly", "monthly", "quarterly"):
        recs = [json.loads(l) for l in open(os.path.join(ROOT, "data", "masked", f"{per}.jsonl")) if l.strip()]
        hs = eh.memora_histories(a.memora_root, per, "dev", recs, structured=True)
        i = eh.write_set(os.path.join(a.out, f"memora_{per}_dev.jsonl"), hs, {"set": f"memora/{per}", "split": "dev", "sessions_format": "structured"})
        print(i["file"], i["histories"], "histories", i["questions"], "questions")


if __name__ == "__main__":
    main()
