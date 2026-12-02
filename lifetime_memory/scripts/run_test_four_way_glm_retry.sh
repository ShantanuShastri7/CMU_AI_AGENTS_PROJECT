#!/bin/bash
# Second reader (GLM-5.3-Flash on the course endpoint) on the same Memora TEST histories and conditions. 3 variants x 20 shards.
# Needs the key in the repo's env file; this script never reads it. Plan: LIFETIME_MEMORY_TEAM_HANDOFF.md
cd "$(dirname "$0")/.." || exit 1
D=results/test_four_way
for v in none kind_model word_prior; do
  for k in $(seq 0 19); do
    OPENAI_MODEL=zai-org/GLM-5.3-Flash .venv/bin/python -I -B scripts/canvas_cli.py run --config $D/config_glm_$v.toml --env-file .env \
      --data $D/hist_glm/${v}_$k.jsonl --run-dir $D/run_glm_${v}_$k \
      --cache $D/cache_glm_${v}_$k.sqlite --retry-errors > $D/log_glm_retry_${v}_$k.txt 2>&1 &
  done
done
wait
echo finished
