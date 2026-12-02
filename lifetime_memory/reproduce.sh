#!/bin/bash
# Reproduce every number from raw inputs.
#   ./reproduce.sh           download data if missing, build items, score dev
#   ./reproduce.sh --final   also score the held-out test split, in ONE process: one line in results/test_touch.log.
#                            Refuses unless docs/freeze/manifest.txt exists and matches the current files
#                            (create it at the freeze: .venv/bin/python scripts/freeze_check.py --manifest docs/freeze/manifest.txt)
#   --window 1h-1y           probe-delay range for every scoring run, dev and test (default 1m-10y, the run_eval default)
#   --also-window 1h-1y      named secondary probe window, scored in the same process and the same test touch (tag delay1h1y)
#   --masked-test            also run the gated masked-update test scoring on Memora (scripts/score_masked.py --split test --final).
#                            One touch only: refuses if results/masked/test_touch.log exists (it does after the 19 Nov 21:17 touch),
#                            and score_masked.py itself also refuses without a matching docs/freeze/manifest.txt.
#   --canvas                 also score the shared-harness runs on the masked dev pairs and redraw the figure (no model call; reads
#                            results/canvas_dev/run_*). To regenerate the runs themselves (reader calls, course credit, about $3.4):
#                            scripts/export_structured_dev.py, the harness runs described in LIFETIME_MEMORY_TEAM_HANDOFF.md,
#                            scripts/lifetime_status.py, then scripts/run_life.sh. Needs the teammates' harness cloned read-only
#                            at ~/work-data/11768/teammate-repo and the reader key in the repo's env file.
#   --dry-run                print the commands and check the gates; run nothing, touch no data
# What one run rebuilds (after the UDS-Time dev table): masked probe sets (scripts/build_masked.py -> data/masked/, results/masked/counts.md,
# inventory.md), masked dev table (scripts/score_masked.py -> results/masked/dev_*.md), fixed-gap table (scripts/fixed_gap.py ->
# results/dev_explore/fixed_gap.md). All dev only, no model calls.
# Downloads needed (not fetched by this script except UDS-Time and EWT):
#   UDS-Time and UD English EWT r1.2   fetched automatically into data/raw/
#   Memora at ~/work-data/11768/memora (data/ inside), commit a6493188efc836d6511ed5e4163fe3ba87da30ff   manual clone; masked steps need it
#   LongMemEval-S cleaned json at ~/work-data/11768/lme/longmemeval_s_cleaned.json   manual; build_masked.py reads it for the note-only LongMemEval probes
# Not regenerated here (cached replies are used): model replies.
#   Sail hosted model replies (scripts/api_predict.py, course credit, about $0.3 in total) and the masked reply files under data/masked/replies/
#   Babel jobs (free GPU): Qwen3-8B/32B act replies and the UDS probe, see babel/README.md and babel/*.sbatch
# LLM replies are cached in data/predictions/*.jsonl. To regenerate them on the cluster:
#   see babel/README.md (one sbatch per model; free GPU time, no API cost).
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
FINAL=0; DRY=0; MTEST=0; CANVAS=0; WINDOW=""; ALSO=""
while [ $# -gt 0 ]; do
  case "$1" in
    --final) FINAL=1 ;;
    --masked-test) MTEST=1 ;;
    --canvas) CANVAS=1 ;;
    --dry-run) DRY=1 ;;
    --window) WINDOW="$2"; shift ;;
    --also-window) ALSO="$2"; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done
WARG=()
[ -n "$WINDOW" ] && WARG=(--delay "$WINDOW")
[ -n "$ALSO" ] && WARG+=(--also-window "$ALSO")
run() { if [ "$DRY" = 1 ]; then echo "+ $*"; else "$@"; fi; }
LLMS=()
# main wording = act (decision D, 2026-11-19); built by scripts/build_act_files.py from the dev and test replies
for f in data/predictions/qwen3_8b_act.jsonl data/predictions/qwen3_32b_act.jsonl data/predictions/sail_dsv4flash_act.jsonl; do
  [ "$DRY" = 1 ] || [ -f "$f" ] && LLMS+=(--llm "$(basename "$f" _act.jsonl)=$f")
done
if [ "$FINAL" = 1 ]; then
  if [ ! -f docs/freeze/manifest.txt ]; then echo "Refusing --final: no docs/freeze/manifest.txt (freeze not recorded)." >&2; exit 3; fi
  "$PY" scripts/freeze_check.py --verify docs/freeze/manifest.txt ${WINDOW:+--window "$WINDOW"} ${ALSO:+--also-window "$ALSO"} || { echo "Refusing --final: freeze check failed." >&2; exit 3; }
fi
MASKED_STEPS() {
  run "$PY" scripts/build_masked.py
  run "$PY" scripts/score_masked.py
  run "$PY" scripts/fixed_gap.py
}
if [ "$MTEST" = 1 ] && [ -f results/masked/test_touch.log ]; then
  echo "Refusing --masked-test: results/masked/test_touch.log exists (Memora test already touched once)." >&2; exit 3
fi
if [ "$DRY" = 1 ]; then
  run "$PY" scripts/run_eval.py --split dev --with-construct ${WARG[@]+"${WARG[@]}"} ${LLMS[@]+"${LLMS[@]}"}
  [ "$FINAL" = 1 ] && run "$PY" scripts/run_eval.py --split test --final --with-construct ${WARG[@]+"${WARG[@]}"} ${LLMS[@]+"${LLMS[@]}"}
  MASKED_STEPS
  [ "$CANVAS" = 1 ] && { run "$PY" scripts/score_canvas.py; run "$PY" scripts/figure_gap_lift.py; }
  [ "$MTEST" = 1 ] && run "$PY" scripts/score_masked.py --split test --final
  exit 0
fi
if [ ! -x "$PY" ]; then
  uv venv -q --python 3.12 .venv
  uv pip install -q --python "$PY" -r requirements.txt
fi
if [ ! -f data/raw/uds_time/time.json ]; then
  mkdir -p data/raw/uds_time data/raw/ud_ewt
  curl -sL -o data/raw/uds_time/time.zip https://raw.githubusercontent.com/decompositional-semantics-initiative/decomp/master/decomp/data/2.0/raw/sentence/annotations/time.zip
  (cd data/raw/uds_time && unzip -o -q time.zip)
fi
if [ ! -f data/raw/uds_time/genericity.json ]; then
  curl -sL -o data/raw/uds_time/genericity.zip https://raw.githubusercontent.com/decompositional-semantics-initiative/decomp/master/decomp/data/2.0/raw/sentence/annotations/genericity.zip
  (cd data/raw/uds_time && unzip -o -q genericity.zip)
fi
if [ ! -f data/raw/ud_ewt/UD_English-EWT-r1.2/en-ud-dev.conllu ]; then
  curl -sL -o data/raw/ud_ewt/r1.2.zip https://github.com/UniversalDependencies/UD_English-EWT/archive/r1.2.zip
  (cd data/raw/ud_ewt && unzip -o -q r1.2.zip)
fi
$PY tests/test_stream.py
$PY scripts/build_items.py
$PY scripts/make_prompts.py
$PY scripts/run_eval.py --split dev --with-construct ${WARG[@]+"${WARG[@]}"} ${LLMS[@]+"${LLMS[@]}"}
if [ "$FINAL" = 1 ]; then
  $PY scripts/run_eval.py --split test --final --with-construct ${WARG[@]+"${WARG[@]}"} ${LLMS[@]+"${LLMS[@]}"}
fi
if [ -d "$HOME/work-data/11768/memora/data" ]; then
  MASKED_STEPS
else
  echo "Skipping masked steps: Memora not found at ~/work-data/11768/memora (see header)." >&2
  [ "$MTEST" = 1 ] && exit 3
fi
if [ "$CANVAS" = 1 ]; then
  $PY scripts/score_canvas.py
  $PY scripts/figure_gap_lift.py
fi
if [ "$MTEST" = 1 ]; then
  $PY scripts/score_masked.py --split test --final
fi
