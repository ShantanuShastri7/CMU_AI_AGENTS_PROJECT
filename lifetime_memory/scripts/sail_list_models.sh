#!/bin/bash
# Lists the models that the course endpoint offers (one request, no model call, no cost). Never prints the key.
cd "$(dirname "$0")/.." || exit 1
set -a
. ./.env
set +a
.venv/bin/python -I -B scripts/api_predict.py --list-models 2>&1 | head -60
