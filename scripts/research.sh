#!/usr/bin/env bash
# Run from any directory. Each paid phase is explicit; there is no automatic
# full-project loop. Existing results and validated extraction chunks resume.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

CANVAS_PHASE="${1:-help}"
CANVAS_RUN_ROOT="${CANVAS_RUN_ROOT:-runs/research-v1}"
CANVAS_SELECTION_ROOT="${CANVAS_SELECTION_ROOT:-data/prepared/selections}"
CANVAS_JUDGE_CONFIG="${CANVAS_JUDGE_CONFIG:-configs/research_judge_fireworks.toml}"
CANVAS_JUDGE_ENV_FILE="${CANVAS_JUDGE_ENV_FILE:-.env}"

canvas() { uv run python -m memory_canvas "$@"; }
canvas_env() {
    if [[ -n "${CANVAS_ENV_FILE:-}" ]]; then return; fi
    CANVAS_PROVIDER="$(uv run python -c 'import tomllib; print(tomllib.load(open("configs/research.toml","rb"))["extends"])')"
    case "$CANVAS_PROVIDER" in
        modal_a2.toml) CANVAS_ENV_FILE="../A2/CMU_AI_AGENTS_A2/.env" ;;
        base.toml) CANVAS_ENV_FILE="../A1/CMU_AI_Agents_A1/.env" ;;
        fireworks.toml) CANVAS_ENV_FILE=".env" ;;
        *) printf '%s\n' 'Set CANVAS_ENV_FILE for your custom provider profile.' >&2; return 2 ;;
    esac
}
canvas_run() {
    local dataset="$1" selection="$2" config="$3" label="$4"
    shift 4
    if [[ ! -f "$dataset" || ! -f "$selection" ]]; then
        printf 'Missing prepared dataset or selection: %s\nRun bash scripts/research.sh prepare first and check that it completes successfully.\n' "$selection" >&2
        return 2
    fi
    canvas_env
    printf 'Run output: %s/%s\n' "$CANVAS_RUN_ROOT" "$label"
    canvas run --config "$config" --env-file "$CANVAS_ENV_FILE" --data "$dataset" \
        --selection "$selection" --run-dir "$CANVAS_RUN_ROOT/$label" --retry-errors "$@"
}
canvas_judge() {
    local label="$1"
    canvas judge --config "$CANVAS_JUDGE_CONFIG" --env-file "$CANVAS_JUDGE_ENV_FILE" \
        --data data/prepared/lme-s.jsonl --run-dir "$CANVAS_RUN_ROOT/$label" \
        --upstream-evaluator vendor/LongMemEval/src/evaluation/evaluate_qa.py \
        --output "$CANVAS_RUN_ROOT/$label/judgments.jsonl"
    canvas summarize --run-dir "$CANVAS_RUN_ROOT/$label" \
        --judge-file "$CANVAS_RUN_ROOT/$label/judgments.jsonl" \
        --output "$CANVAS_RUN_ROOT/$label/table.json"
}

case "$CANVAS_PHASE" in
    help)
        cat <<'HELP'
Usage: bash scripts/research.sh PHASE

Free/local: setup, prepare, doctor, doctor-judge, preview-facts, preview-lme, setup-judge, tables
Paid inference: probe-judge, smoke, dev-facts, probe-lme, dev-lme, test-facts, test-lme, judge-probe, judge-dev, judge-test

Default extractor/reader: Sail using existing A1 OPENAI_* settings.
Default judge: Fireworks using Project/.env FIREWORKS_* settings.
Select a different underlying model for the judge, not merely a different provider.
Select provider in configs/research.toml BEFORE development; keep it fixed for final tests.
Optional environment: CANVAS_ENV_FILE, CANVAS_RUN_ROOT, CANVAS_SELECTION_ROOT,
CANVAS_JUDGE_CONFIG, CANVAS_JUDGE_ENV_FILE.
Same commands resume incomplete runs. Inspect errors/usage before another invocation;
budgets reset each invocation. Change CANVAS_RUN_ROOT after changing config/code/model.
See RUN_RESEARCH.md for the full protocol and human review checkpoints.
HELP
        ;;
    setup)
        uv sync --extra data
        uv run python -m unittest discover -s tests -v
        ;;
    prepare)
        mkdir -p data/prepared
        if [[ ! -f data/prepared/fact6k.jsonl ]]; then
            canvas prepare --benchmark mab --split Conflict_Resolution --revision main \
                --source-regex '^factconsolidation_(sh|mh)_6k$' --output data/prepared/fact6k.jsonl
        fi
        if [[ ! -f data/prepared/lme-s.jsonl ]]; then
            canvas prepare --benchmark lme --revision main --output data/prepared/lme-s.jsonl
        fi
        uv run python scripts/make_research_splits.py --output-dir "$CANVAS_SELECTION_ROOT"
        ;;
    doctor)
        canvas_env
        canvas doctor --config configs/research_all.toml --env-file "$CANVAS_ENV_FILE"
        ;;
    doctor-judge)
        canvas doctor --config "$CANVAS_JUDGE_CONFIG" --role judge --env-file "$CANVAS_JUDGE_ENV_FILE"
        ;;
    probe-judge)
        canvas probe --config "$CANVAS_JUDGE_CONFIG" --role judge --env-file "$CANVAS_JUDGE_ENV_FILE"
        ;;
    preview-facts|preview-lme)
        if [[ "$CANVAS_PHASE" == preview-facts ]]; then
            canvas preview --config configs/research_all.toml --data data/prepared/fact6k.jsonl \
                --selection "$CANVAS_SELECTION_ROOT/facts-test.json"
        else
            canvas preview --config configs/research_all.toml --data data/prepared/lme-s.jsonl \
                --selection "$CANVAS_SELECTION_ROOT/lme-test.json"
        fi
        ;;
    smoke)
        canvas_run data/prepared/fact6k.jsonl "$CANVAS_SELECTION_ROOT/facts-dev.json" configs/research_baseline.toml smoke --limit 1
        ;;
    dev-facts)
        canvas_run data/prepared/fact6k.jsonl "$CANVAS_SELECTION_ROOT/facts-dev.json" configs/research_all.toml dev-facts
        canvas summarize --run-dir "$CANVAS_RUN_ROOT/dev-facts" --output "$CANVAS_RUN_ROOT/dev-facts/table.json"
        ;;
    dev-lme)
        canvas_run data/prepared/lme-s.jsonl "$CANVAS_SELECTION_ROOT/lme-dev.json" configs/research_pair.toml dev-lme
        ;;
    probe-lme)
        canvas_run data/prepared/lme-s.jsonl "$CANVAS_SELECTION_ROOT/lme-dev.json" configs/research_pair.toml probe-lme --limit 1
        ;;
    test-facts)
        canvas_run data/prepared/fact6k.jsonl "$CANVAS_SELECTION_ROOT/facts-test.json" configs/research_all.toml test-facts
        canvas summarize --run-dir "$CANVAS_RUN_ROOT/test-facts" --output "$CANVAS_RUN_ROOT/test-facts/table.json"
        ;;
    test-lme)
        canvas_run data/prepared/lme-s.jsonl "$CANVAS_SELECTION_ROOT/lme-test.json" configs/research_all.toml test-lme
        ;;
    setup-judge)
        mkdir -p vendor
        if [[ ! -f vendor/LongMemEval/src/evaluation/evaluate_qa.py ]]; then
            git clone --depth 1 https://github.com/xiaowu0162/LongMemEval.git vendor/LongMemEval
        fi
        git -C vendor/LongMemEval rev-parse HEAD
        ;;
    judge-probe) canvas_judge probe-lme ;;
    judge-dev) canvas_judge dev-lme ;;
    judge-test) canvas_judge test-lme ;;
    tables)
        canvas summarize --run-dir "$CANVAS_RUN_ROOT/test-facts" --output "$CANVAS_RUN_ROOT/test-facts/table.json"
        canvas summarize --run-dir "$CANVAS_RUN_ROOT/test-lme" \
            --judge-file "$CANVAS_RUN_ROOT/test-lme/judgments.jsonl" --output "$CANVAS_RUN_ROOT/test-lme/table.json"
        uv run python - "$CANVAS_RUN_ROOT" <<'PY'
import json
from pathlib import Path
import sys
root = Path(sys.argv[1])
for name in ('test-facts', 'test-lme'):
    summary = json.loads((root / name / 'table.json').read_text())
    if not summary['all_planned_successful'] or not summary['all_planned_scored']:
        raise SystemExit(f'{name} is incomplete: finish generation and scoring before comparing results')
print('Both final runs have complete generation and scoring coverage.')
PY
        ;;
    *) printf 'Unknown phase: %s\n' "$CANVAS_PHASE" >&2; exit 2 ;;
esac
