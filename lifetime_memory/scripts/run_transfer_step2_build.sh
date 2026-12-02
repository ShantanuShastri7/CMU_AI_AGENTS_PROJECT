#!/bin/bash
cd "$(dirname "$0")/.." && .venv/bin/python -I -B scripts/transfer_step2_build.py --env-file .env "$@"
