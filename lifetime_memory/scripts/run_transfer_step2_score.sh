#!/bin/bash
cd "$(dirname "$0")/.." && .venv/bin/python -I -B scripts/transfer_step2.py score --env-file .env "$@"
