#!/bin/bash
# Free check that the final harness can reach its judge (Fireworks glm-5p3) and reader (Sail) with the course keys. Does not print keys.
cd ~/work-data/11768/teammate-final || exit 1
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
PY="$HOME/Desktop/11768 project/.venv/bin/python"
ENVF="$HOME/Desktop/11768 project/.env"
echo "== judge"
FIREWORKS_MODEL=accounts/fireworks/models/glm-5p3 "$PY" -m memory_canvas doctor --config configs/research_judge_fireworks.toml --role judge --env-file "$ENVF" 2>&1 | head -20
echo "== reader"
OPENAI_MODEL=deepseek/deepseek-v4-flash-0731 "$PY" -m memory_canvas doctor --config configs/research_all.toml --env-file "$ENVF" 2>&1 | head -20
