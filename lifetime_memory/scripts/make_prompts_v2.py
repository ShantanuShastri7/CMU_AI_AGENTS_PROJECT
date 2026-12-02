"""Dev-only prompt variants for loop round 2: v2act (how long the act itself lasts) and
v2content (how long what the word describes stays true). Writes one file with ids prefixed
by the variant name; split the predictions by prefix."""
import argparse, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vh import prompt, buckets

CHOICES = "Choose exactly one of: " + ", ".join(buckets.NAMES) + ".\nAnswer with that single word only."
VARIANTS = {
    "v2act": ("Read the sentence and focus on the situation described by the word in [brackets].\n\n"
              "Sentence: {marked}\n\n"
              "How long does this action, event or state itself last? If it is an act of saying, "
              "thinking or feeling, time the act itself, not what it is about. " + CHOICES),
    "v2content": ("Read the sentence and focus on the word in [brackets].\n\n"
                  "Sentence: {marked}\n\n"
                  "Suppose this sentence is stored as a fact about the world. Counting from when it was "
                  "written, how long does what the bracketed word describes stay true? " + CHOICES),
}
ap = argparse.ArgumentParser()
ap.add_argument("--split", default="dev", choices=["train", "dev", "test"])
ap.add_argument("--variants", nargs="+", default=list(VARIANTS))
args = ap.parse_args()
root = os.path.join(os.path.dirname(__file__), "..")
items = [json.loads(l) for l in open(os.path.join(root, "data", "processed", "items.jsonl"))]
out = os.path.join(root, "data", "predictions", "prompts_v2_%s.jsonl" % args.split if args.variants == list(VARIANTS) else "prompts_%s_%s.jsonl" % ("_".join(args.variants), args.split))
n = 0
with open(out, "w") as f:
    for it in items:
        if it["split"] == args.split and len(it["labels"]) >= 2:
            for v in args.variants:
                t = VARIANTS[v]
                f.write(json.dumps({"id": v + "::" + it["id"], "prompt": t.format(marked=prompt.mark(it))}) + "\n")
                n += 1
print("prompts", n, "->", out)
