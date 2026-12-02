#!/bin/bash
# Step 2 reader runs for the hidden-update facts (cbt) and the ordinary-question harm check (pilot). Never reads the env file.
cd "$(dirname "$0")/.." || exit 1
for s in cbt pilot; do
  for v in none wp_hard wp_soft kind_hard kind_soft tuned_hard tuned_soft; do
    .venv/bin/python -I -B scripts/canvas_cli.py run --config results/transfer/cfg/${s}_$v.toml --env-file .env \
      --data results/transfer/hist/${s}_$v.jsonl --run-dir results/transfer/run_${s}_$v \
      --cache results/transfer/cache_run_${s}_$v.sqlite > results/transfer/log_run_${s}_$v.txt 2>&1 &
  done
done
wait
