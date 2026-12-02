"""After the single test touch: list the test probes the word prior answers wrongly (predictors fitted on dev only, nothing refitted on test)."""
import collections, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import score_masked as S
from vh import masked_eval as E

ROOT = S.ROOT
assert os.path.exists(os.path.join(ROOT, "results", "masked", "test_touch.log")), "run only after the test touch"
dev, test = S.load_split(ROOT, "dev"), S.load_split(ROOT, "test")
ids = {r["id"] for r in dev + test}
ctx = E.Ctx(S.sessions_for(dev + test, os.path.expanduser("~/work-data/11768/memora/data")))
preds = S.build_final_preds(ROOT, ids, None)
fitted = S.fit_on_dev({"word_prior": preds["word_prior"]}, E.group_pairs(dev), ctx)
m = E.predict_all(fitted["word_prior"], test, ctx)
wrong = [r for r in test if m[r["id"]] != bool(r["gold"]["holds"])]
cnt = collections.Counter((r["input"]["kind"], "masked, answered still true" if not r["gold"]["holds"] else "control, answered ended") for r in wrong)
print(len(wrong), "wrong of", len(test)); [print(k, v) for k, v in cnt.most_common(12)]
random.Random(1768).shuffle(wrong)
with open(os.path.join(ROOT, "results", "masked", "test_cases.jsonl"), "w") as fh:
    for r in wrong[:40]:
        fh.write(json.dumps({"id": r["id"], "kind": r["input"]["kind"], "class": r["gold"]["class"], "operation": r["gold"]["operation"], "holds": r["gold"]["holds"], "answered": m[r["id"]], "gap_days": r["meta"]["gap_days"], "statement": r["input"]["statement"][:160]}) + "\n")
