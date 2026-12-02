"""Freeze manifest for the masked-update measurement: what is hashed, writing it, and checking it.

Manifest lines: '# key=value' header lines (split rule, seed, bands, personas, rows) then '<sha256[:16]>  <path>'.
verify_manifest returns a list of problems (empty = frozen state intact): a header that differs from the one the
current code would write, a missing or changed file, or an empty manifest.
"""
import glob
import hashlib
import json
import os

from . import masked

CODE = ["vh/masked.py", "vh/masked_eval.py", "vh/masked_models.py", "vh/masked_freeze.py", "vh/predictors.py",
        "vh/buckets.py", "vh/readout.py", "vh/prompt.py", "scripts/build_masked.py", "scripts/score_masked.py",
        "scripts/make_masked_prompts.py", "scripts/write_masked_manifest.py", "tests/test_masked.py",
        "babel/probe_masked.sbatch", "data/processed/items.jsonl", "data/masked/counts.json"]
DATA_GLOBS = ["data/masked/*.jsonl", "data/masked/replies/*.jsonl", "data/predictions/qwen3_8b_probe_masked*_test.jsonl"]
ROWS = ["never_expire", "always_expire", "one_tuned_lifetime", "per_class_lifetime", "per_kind_lifetime", "newest_first",
        "word_prior", "zero_shot_readout", "zero_shot_staystrue", "read_time_baseline", "per_kind_inferred_by_model",
        "uds_probe_qwen3_8b", "endpoint_oracle"]
FIT_NOTE = ("fitted on Memora dev: one_tuned_lifetime,per_class_lifetime,per_kind_lifetime,newest_first and one shift each for "
            "word_prior,zero_shot_readout,zero_shot_staystrue,uds_probe_qwen3_8b; not fitted: read_time_baseline, replies, table")


def sha(root, p):
    return hashlib.sha256(open(os.path.join(root, p), "rb").read()).hexdigest()[:16]


def frozen_files(root):
    out = [p for p in CODE if os.path.exists(os.path.join(root, p))]
    for g in DATA_GLOBS:
        out += sorted(os.path.relpath(f, root) for f in glob.glob(os.path.join(root, g)))
    return sorted(set(out))


def header(root):
    split = json.load(open(os.path.join(root, "data/masked/counts.json")))["split"]
    return [f"# seed={masked.SEED}", f"# bands={','.join(masked.BAND_NAMES)}", f"# match_tolerance={masked.MATCH_TOL}",
            f"# dev={','.join(split['dev'])}", f"# test={','.join(split['test'])}", f"# rows={','.join(ROWS)}",
            f"# fitting={FIT_NOTE}"]


def write_manifest(root, out):
    lines = header(root) + [f"{sha(root, p)}  {p}" for p in frozen_files(root)]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    open(out, "w").write("\n".join(lines) + "\n")
    return len(lines)


def verify_manifest(root, path):
    problems, listed, hdr = [], 0, []
    for line in open(path):
        line = line.rstrip("\n")
        if line.startswith("#"):
            hdr.append(line)
        elif line.strip():
            h, p = line.split("  ", 1)
            listed += 1
            if not os.path.exists(os.path.join(root, p)):
                problems.append(f"missing: {p}")
            elif sha(root, p) != h:
                problems.append(f"changed since the freeze: {p}")
    if hdr != header(root):
        problems.append("header (seed, bands, split, rows) differs from the frozen one")
    if listed == 0:
        problems.append("manifest lists no files")
    return problems
