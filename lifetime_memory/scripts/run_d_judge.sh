#!/bin/bash
# Judges the Run D answers (replay, set, setadd) with Fireworks glm-5p3 on the course key, rubric and judge config unchanged. Key never printed.
# Needs FIREWORKS_API_KEY in the project env file; the free doctor check runs first and stops if it is missing.
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE/.." || exit 1   # repo root: configs/, data/prepared/, runs/, vendor/ are read from here
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
PROJ="$HERE"
PY="$PROJ/.venv/bin/python"
ENVF="$PROJ/.env"
export FIREWORKS_MODEL=accounts/fireworks/models/glm-5p3
D=$("$PY" -m memory_canvas doctor --config configs/research_judge_fireworks.toml --role judge --env-file "$ENVF" 2>&1); if echo "$D" | grep -qi "error\|not set\|missing"; then echo "doctor: FAIL (judge key missing or invalid); stopping"; exit 1; fi
echo "doctor: pass"
for v in none none2 set setadd; do
  echo "== judge $v"; OUT_J="$PROJ/results/run_d/$v/test-lme/judgments.jsonl"
  "$PY" -m memory_canvas judge --config configs/research_judge_fireworks.toml --env-file "$ENVF" \
    --data data/prepared/lme-s.jsonl --run-dir "$PROJ/results/run_d/$v/test-lme" \
    --upstream-evaluator vendor/LongMemEval/src/evaluation/evaluate_qa.py \
    --output "$PROJ/results/run_d/$v/test-lme/judgments.jsonl" --cache "$PROJ/results/run_d/judge_cache.sqlite" >/dev/null 2>&1; echo "judgment rows: $(wc -l < "$OUT_J" 2>/dev/null)"
done
echo "== judge his frozen predictions on our key (judge repeatability check)"; OUT_J="$PROJ/results/run_d/frozen_rejudge/judgments.jsonl"
"$PY" -m memory_canvas judge --config configs/research_judge_fireworks.toml --env-file "$ENVF" \
  --data data/prepared/lme-s.jsonl --run-dir "$PWD/runs/research-sail-v7/test-lme" \
  --upstream-evaluator vendor/LongMemEval/src/evaluation/evaluate_qa.py \
  --output "$PROJ/results/run_d/frozen_rejudge/judgments.jsonl" --cache "$PROJ/results/run_d/judge_cache.sqlite" >/dev/null 2>&1; echo "judgment rows: $(wc -l < "$OUT_J" 2>/dev/null)"
echo "== table (harmed / fixed / net with the replay-to-replay noise beside each variant)"
"$PY" -I -B "$PROJ/scripts/run_d_table.py" | head -60
