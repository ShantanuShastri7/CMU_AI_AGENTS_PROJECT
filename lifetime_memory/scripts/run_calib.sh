#!/bin/bash
# Calibration: extract two LongMemEval-S histories with the harness (course credit, cents). Usage: scripts/run_calib.sh
cd "$(dirname "$0")/.." || exit 1
for i in 0 1; do
  .venv/bin/python -I -B scripts/canvas_cli.py run --config results/lme_pilot/config_extract.toml --env-file .env \
    --data results/lme_pilot/calib_$i.jsonl --run-dir results/lme_pilot/run_calib_$i --cache results/lme_pilot/cache_calib_$i.sqlite \
    > results/lme_pilot/log_calib_$i.txt 2>&1 &
done
wait
