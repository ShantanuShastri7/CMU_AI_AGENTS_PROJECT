#!/bin/bash
# Plumbing check for the second reader on 6 DEV questions (no test data). Shows status, reply and tokens; never prints the key.
cd "$(dirname "$0")/.." || exit 1
D=results/test_four_way
rm -rf $D/run_pilot_glm $D/cache_pilot_glm.sqlite
OPENAI_MODEL=zai-org/GLM-5.3-Flash .venv/bin/python -I -B scripts/canvas_cli.py run --config $D/config_glm_pilot.toml --env-file .env \
  --data $D/pilot_dev_history.jsonl --run-dir $D/run_pilot_glm --cache $D/cache_pilot_glm.sqlite > $D/log_pilot_glm.txt 2>&1
tail -5 $D/log_pilot_glm.txt | cut -c1-200
.venv/bin/python -I -B - <<'EOF'
import json
for l in open("results/test_four_way/run_pilot_glm/results.jsonl"):
    x = json.loads(l)
    print(x["condition"], x["status"], repr((x.get("prediction") or "")[:60]), x.get("reader_usage"), x.get("error", ""))
EOF
