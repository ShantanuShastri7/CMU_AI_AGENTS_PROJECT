#!/bin/bash
# Usage: bash scripts/run_d_headverb.sh gate|read   (course Sail reader; key comes from the project env file and is never printed)
cd "$(dirname "$0")/.." || exit 1
OPENAI_MODEL=deepseek/deepseek-v4-flash-0731 .venv/bin/python -I -B scripts/run_d_headverb.py "$1" --env-file "$PWD/.env"
