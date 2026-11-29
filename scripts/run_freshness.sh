#!/usr/bin/env bash
# Run the reader-side freshness experiment (configs/freshness, Sail Research) and its reports.
#
#   bash scripts/run_freshness.sh development LABEL [run|preview]
#   bash scripts/run_freshness.sh test LABEL [run|preview]
#
# development: my 12 open-ended timelines (baseline three times, for the noise floor), with the
# usual top 8 and the supplementary top 32, and Raj's 20 development timelines.
# test: my 40 open-ended timelines only, top 8 and top 32, three replicates for baseline and
# status. It refuses to start unless everything matches results/freshness/frozen.json.
# Baseline runs first and answers every probe; the other variants reuse its extraction from the
# shared cache and answer action probes only. Requests are sent by SHARDS (default 6) parallel
# processes (scripts/warm_cache.py), then each official run replays them in order. LABEL names the
# run folder, e.g. r1 for wording round 1. Rerunning the same command resumes. Needs an .env with
# CBT_BASE_URL and CBT_API_KEY.
set -euo pipefail

split="${1:-}"
label="${2:-}"
mode="${3:-run}"
if [[ ( "$split" != development && "$split" != test ) || -z "$label" || ( "$mode" != run && "$mode" != preview ) ]]; then
    sed -n '2,16p' "$0" >&2
    exit 2
fi
cd "$(dirname "$0")/.."

data="data/freshness/${split}.jsonl"
cache="runs/freshness/cache-${split}.sqlite"
root="runs/freshness/${split}-${label}"

run_suite() {  # name, suite, data file, selection file, config prefix, configs...
    local name="$1" suite="$2" file="$3" actions="$4" prefix="$5"
    shift 5
    local report=()
    for config in "$@"; do
        local variant="${config%_x3}"
        local toml="configs/freshness/${prefix}${config}.toml"
        local select=()
        [[ "$variant" == baseline ]] || select=(--selection "$actions")
        if [[ "$mode" == preview ]]; then
            echo "== $name $config"
            python3 -m memory_canvas preview --config "$toml" --data "$file" ${select[@]+"${select[@]}"}
        else
            # Requests are sent in parallel shards first. The run below replays them in order.
            python3 scripts/warm_cache.py --config "$toml" --env-file .env --data "$file" \
                ${select[@]+"${select[@]}"} --cache "$cache" --work-dir "$root/warm/$name-$config" --shards "${SHARDS:-6}"
            python3 -m memory_canvas run --config "$toml" --env-file .env --data "$file" \
                ${select[@]+"${select[@]}"} --run-dir "$root/$name-$variant" --cache "$cache" --retry-errors
            report+=(--run "$variant=$root/$name-$variant")
        fi
    done
    if [[ "$mode" == run ]]; then
        local primary=()
        # The comparison declared in the brief. It is the top-8 condition, not the supplementary one.
        [[ "$name" == open_ended ]] && primary=(--primary C2/status_hint/matched_pair)
        python3 -m memory_canvas.freshness_report --suite "$suite" --data "$file" "${report[@]}" \
            ${primary[@]+"${primary[@]}"} --name "${split}_${label}_${name}" --output-dir "$root/report"
    fi
}

mkdir -p runs/freshness data/freshness data/prepared
if [[ "$split" == development ]]; then
    python3 -m memory_canvas.freshness_suite prepare --split development --output "$data"
    python3 -m memory_canvas.freshness_suite actions --data "$data" --output data/freshness/development_actions.json
    raj=data/prepared/retention-development.jsonl
    python3 -m memory_canvas.retention_suite prepare --split development --output "$raj"
    python3 -m memory_canvas.freshness_suite actions --data "$raj" --output data/freshness/retention_development_actions.json
    # Three baseline replicates show how many choices change by chance alone.
    run_suite open_ended open_ended "$data" data/freshness/development_actions.json "" baseline_x3 status status_hint
    run_suite top32 open_ended "$data" data/freshness/development_actions.json top32_ baseline_x3 status status_hint
    run_suite retention retention "$raj" data/freshness/retention_development_actions.json "" baseline status status_hint
else
    # The test set is used as committed, never regenerated here.
    [[ "$mode" == preview ]] || python3 scripts/freeze_freshness.py check
    run_suite open_ended open_ended "$data" data/freshness/test_actions.json "" baseline_x3 status_x3 status_hint
    run_suite top32 open_ended "$data" data/freshness/test_actions.json top32_ baseline_x3 status_x3 status_hint
fi
