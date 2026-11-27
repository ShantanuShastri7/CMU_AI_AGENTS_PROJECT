#!/usr/bin/env bash
set -euo pipefail

split="${1:-}"
mode="${2:-run}"
if [[ ( "$split" != development && "$split" != test ) || ( "$mode" != run && "$mode" != preview ) ]]; then
    echo "Usage: bash scripts/run_retention_fireworks.sh {development|test} [run|preview]" >&2
    exit 2
fi

cd "$(dirname "$0")/.."
data="data/prepared/retention-${split}.jsonl"
run_root="runs/retention-fireworks-${split}-v3"
cache="runs/retention-fireworks-${split}/requests.sqlite"

python3 -m memory_canvas.retention_suite prepare --split "$split" --output "$data"
if [[ "$mode" == run ]]; then
    python3 -m memory_canvas doctor --config configs/retention_fireworks_reference.toml
fi

for variant in reference tight roomy; do
    config="configs/retention_fireworks_${variant}.toml"
    if [[ "$mode" == preview ]]; then
        python3 -m memory_canvas preview --config "$config" --data "$data"
    else
        python3 -m memory_canvas run --config "$config" --data "$data" \
            --run-dir "$run_root/$variant" --cache "$cache" --retry-errors
    fi
done

if [[ "$mode" == run ]]; then
    python3 -m memory_canvas.retention_suite report --data "$data" --run-root "$run_root" \
        --output "$run_root/report.json"
fi
