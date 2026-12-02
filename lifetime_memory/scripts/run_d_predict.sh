#!/bin/bash
# Usage: bash scripts/run_d_predict.sh [variants]   (course Sail reader; key comes from the project env file and is never printed)
cd "$(dirname "$0")/.." || exit 1
OPENAI_MODEL=deepseek/deepseek-v4-flash-0731 .venv/bin/python -I -B scripts/run_d_predict.py predict --env-file "$PWD/.env" --variants "${1:-none,set,setadd}"
