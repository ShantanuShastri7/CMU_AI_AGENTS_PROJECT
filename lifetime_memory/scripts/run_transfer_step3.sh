#!/bin/bash
# Step 3 reader runs: C0 with the end date in valid_to (lifetime only), 800 sampled dev pairs, one process per source and shard.
# Needs the reader key in the repo's env file; this script never reads it.
cd "$(dirname "$0")/.." || exit 1
for m in kind_model word_prior; do
  for f in results/transfer/mem_life/$m/*.jsonl; do
    n=$(basename "$f" .jsonl)
    .venv/bin/python -I -B scripts/canvas_cli.py run --config results/transfer/config_c0life_$m.toml --env-file .env \
      --data "$f" --run-dir results/transfer/run_c0life_${m}_$n \
      --cache results/transfer/cache_c0life_${m}_$n.sqlite > results/transfer/log_c0life_${m}_$n.txt 2>&1 &
  done
done
wait
