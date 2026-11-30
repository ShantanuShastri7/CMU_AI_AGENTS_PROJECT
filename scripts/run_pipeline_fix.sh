#!/usr/bin/env bash
# Run phase 4 (configs/pipeline_fix, Sail Research) and its reports.
#
#   bash scripts/run_pipeline_fix.sh development LABEL
#   bash scripts/run_pipeline_fix.sh test LABEL
#
# development: the 20 fresh-development timelines, all nine configs once.
# test: the frozen fresh-test timelines, all nine configs once, then R0+E0 and R1+E1 three times on
# the frozen random quarter. It refuses to start unless everything matches
# results/pipeline_fix/frozen.json. The data are used as committed, never generated here.
# R0+E0 runs first and R1+E1 second, for the primary tests, so every config shares one extraction
# per prompt. Requests are sent by WORKERS parallel processes over SHARDS pieces
# (scripts/warm_cache.py), then each official run replays them in order. Requests that were lost
# (for example, timed out) are first sent again in parallel, at most twice, because the official run
# would send them one at a time. For the same reason, warm_planner.py first sends each different
# planner request once for the R2 configs. After every attempt at a step, trust_curve_usage.py stops the
# script if a spending cap is reached. If answers failed,
# retry_extraction.py removes saved extraction replies that failed validation (at most 10 rounds per
# message) and the step is rerun. If it finds nothing to remove, the step is rerun at most twice.
# LABEL names the run folder. Rerunning the same command resumes. Needs an .env with CBT_BASE_URL
# and CBT_API_KEY.
set -euo pipefail

split="${1:-}"
label="${2:-}"
if [[ ( "$split" != development && "$split" != test ) || -z "$label" ]]; then
    sed -n '2,22p' "$0" >&2
    exit 2
fi
cd "$(dirname "$0")/.."
workers="${WORKERS:-64}"
shards="${SHARDS:-300}"
data="data/pipeline_fix/${split}.jsonl"
cache="runs/pipeline_fix/cache-${split}.sqlite"
root="runs/pipeline_fix/${split}-${label}"
record="$root/extraction_retries.jsonl"
configs=(r0_e0 r1_e1 r0_e1 r1_e0 store2400_r0_e0 store2400_r0_e1 k32_e0 r2_e0 r2_e1)

check_spending() {
    python3 scripts/trust_curve_usage.py --runs runs/pipeline_fix --cap-calls 40000 --cap-dollars 15 --check
}

send() {  # config name, extra arguments. Sends what is missing in parallel and keeps every summary.
    local config="$1" work="$root/warm/$1"
    shift
    python3 scripts/warm_cache.py --config "configs/pipeline_fix/${config}.toml" --env-file .env --data "$data" "$@" \
        --cache "$cache" --work-dir "$work" --shards "$shards" --workers "$workers" || return 1
    cp "$work/warm_summary.json" "$work/warm_summary-$(date '+%H%M%S').json"
}

lost_requests() {  # config name. Did the last send fail for any reason other than an invalid extraction reply?
    python3 - "$root/warm/$1/warm_summary.json" <<'PY'
import json, sys
failures = json.load(open(sys.argv[1]))['failures']
sys.exit(not any('Extraction failed for source' not in failure for failure in failures))
PY
}

step() {  # config name, extra arguments such as --selection FILE...
    local config="$1" plain=0 try again
    shift
    local toml="configs/pipeline_fix/${config}.toml"
    if [[ "$config" == r2_* ]]; then
        echo "== $(date '+%H:%M:%S') $config: sending each different planner request once"
        python3 scripts/warm_planner.py --config "$toml" --env-file .env --data "$data" --cache "$cache" \
            --work-dir "$root/warm/planner-$config" --workers "$workers" || return 1
    fi
    # 10 extraction rounds, 2 other reruns and the first run. The inner checks stop it earlier.
    for try in $(seq 1 13); do
        echo "== $(date '+%H:%M:%S') $config: sending requests (try $try)"
        send "$config" "$@" || return 1
        for again in 1 2; do
            lost_requests "$config" || break
            echo "== $(date '+%H:%M:%S') $config: sending lost requests again ($again of 2)"
            send "$config" "$@" || return 1
        done
        if python3 -m memory_canvas run --config "$toml" --env-file .env --data "$data" "$@" \
            --run-dir "$root/$config" --cache "$cache" --retry-errors | tail -6; then
            check_spending || return 1
            return 0
        fi
        check_spending || return 1
        if ! python3 scripts/retry_extraction.py --config "$toml" --data "$data" --cache "$cache" \
            --run-dir "$root/$config" --record "$record" --env-file .env; then
            plain=$((plain + 1))
            echo "== $(date '+%H:%M:%S') $config: answers failed for another reason (plain rerun $plain of 2)"
            [[ "$plain" -le 2 ]] || return 1
        fi
    done
    return 1
}

mkdir -p "$root"
[[ "$split" == development ]] || python3 scripts/freeze_pipeline_fix.py check
report=()
for config in "${configs[@]}"; do
    step "$config"
    report+=(--run "$config=$root/$config")
done
if [[ "$split" == test ]]; then
    for config in r0_e0 r1_e1; do
        step "${config}_x3" --selection data/pipeline_fix/test_subset.json
        report+=(--replicates "$config=$root/${config}_x3")
    done
fi
echo "== $(date '+%H:%M:%S') reports"
python3 -m memory_canvas.pipeline_report --data "$data" "${report[@]}" --name "$split" --output-dir "$root/report"
for config in r0_e0 r1_e1; do
    python3 -m memory_canvas.error_attribution --data "$data" --run "C2=$root/$config" \
        --output-dir "$root/report/attribution_$config" > "$root/report/attribution_$config.log"
done
echo "== $(date '+%H:%M:%S') done"
