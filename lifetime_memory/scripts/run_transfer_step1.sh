#!/bin/bash
# Runs step 1 of the transfer test. Pass --test as the first argument to score the test facts (once).
cd "$(dirname "$0")/.." && .venv/bin/python -I -B scripts/transfer_step1.py --env-file .env "$@"
