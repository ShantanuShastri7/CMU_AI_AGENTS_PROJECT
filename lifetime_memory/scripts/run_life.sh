#!/bin/bash
# Run C3 with lifetime end dates (dev only, provisional reader), one process per source and shard.
# Usage: scripts/run_life.sh   Needs the reader key in the repo's env file; this script never reads it.
cd "$(dirname "$0")/.." || exit 1
for m in kind_model word_prior oracle; do
  for n in weekly monthly q0 q1 q2 q3; do
    .venv/bin/python -I -B scripts/canvas_cli.py run --config results/canvas_dev/config_life_$m.toml --env-file .env \
      --data results/canvas_dev/life/$m/$n.jsonl --run-dir results/canvas_dev/run_life_${m}_$n \
      --cache results/canvas_dev/cache_life_${m}_$n.sqlite > results/canvas_dev/log_life_${m}_$n.txt 2>&1 &
  done
done
wait
