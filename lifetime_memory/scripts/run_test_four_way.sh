#!/bin/bash
# Run C reader runs: Memora masked TEST histories, conditions C0 and C3, for the plain memory and for the two end-date sources.
# 3 variants x 8 shards, one process each. Needs the reader key in the repo's env file; this script never reads it.
cd "$(dirname "$0")/.." || exit 1
D=results/test_four_way
for v in none kind_model word_prior; do
  for k in 0 1 2 3 4 5 6 7; do
    .venv/bin/python -I -B scripts/canvas_cli.py run --config $D/config_$v.toml --env-file .env \
      --data $D/hist/${v}_$k.jsonl --run-dir $D/run_${v}_$k \
      --cache $D/cache_${v}_$k.sqlite > $D/log_${v}_$k.txt 2>&1 &
  done
done
wait
echo finished
