#!/bin/bash
# Extracts facts for the 44 histories in 24 background shards (finished histories in any shard file are skipped).
# Usage: scripts/run_transfer_extract.sh
cd "$(dirname "$0")/.." || exit 1
for i in $(seq 0 23); do
  .venv/bin/python -I -B scripts/lme_ours_extract.py --shard $i --nshards 24 --env-file .env --workdir results/transfer --hist cbt_hist.jsonl --stop-at 0.55 > results/transfer/log_extract_$i.txt 2>&1 &
done
wait
