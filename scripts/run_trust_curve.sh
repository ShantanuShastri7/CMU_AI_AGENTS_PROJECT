#!/usr/bin/env bash
# Run phase 3 (configs/trust_curve, Sail Research) and its report.
#
#   bash scripts/run_trust_curve.sh development LABEL
#   bash scripts/run_trust_curve.sh test LABEL
#
# development: 5 stories per kind and 5 per follow-up type per short kind, all seven versions once.
# test: the frozen stories, all seven versions once, then baseline, status and status_hint three
# times on the frozen random quarter of stories. It refuses to start unless everything matches
# results/trust_curve/frozen.json. The data are used as committed, never generated here.
# Baseline runs first, so every version shares its extraction. Requests are sent by WORKERS
# parallel processes over SHARDS pieces (scripts/warm_cache.py), then each official run replays
# them in order. After every step trust_curve_usage.py stops the script if a spending cap is
# reached. LABEL names the run folder. Rerunning the same command resumes. Needs an .env with
# CBT_BASE_URL and CBT_API_KEY.
set -euo pipefail

split="${1:-}"
label="${2:-}"
if [[ ( "$split" != development && "$split" != test ) || -z "$label" ]]; then
    sed -n '2,16p' "$0" >&2
    exit 2
fi
cd "$(dirname "$0")/.."
workers="${WORKERS:-64}"
shards="${SHARDS:-200}"
data="data/trust_curve/${split}.jsonl"
cache="runs/trust_curve/cache-${split}.sqlite"
root="runs/trust_curve/${split}-${label}"
# Baseline first (its extraction is shared), then the other primary versions, then the ingredients.
versions=(baseline status_hint status status_plain status_no_applicable hint_only status_hint_notool)

step() {  # config name, extra arguments such as --selection FILE...
    local config="$1"
    shift
    local toml="configs/trust_curve/${config}.toml"
    echo "== $(date '+%H:%M:%S') $config: sending requests"
    python3 scripts/warm_cache.py --config "$toml" --env-file .env --data "$data" "$@" --cache "$cache" \
        --work-dir "$root/warm/$config" --shards "$shards" --workers "$workers"
    python3 -m memory_canvas run --config "$toml" --env-file .env --data "$data" "$@" \
        --run-dir "$root/$config" --cache "$cache" --retry-errors | tail -6
    python3 scripts/trust_curve_usage.py --check
}

mkdir -p "$root"
[[ "$split" == development ]] || python3 scripts/freeze_trust_curve.py check
report=()
for version in "${versions[@]}"; do
    step "$version"
    report+=(--run "$version=$root/$version")
done
if [[ "$split" == test ]]; then
    for version in baseline status status_hint; do
        step "${version}_x3" --selection data/trust_curve/test_subset.json
        report+=(--replicates "$version=$root/${version}_x3")
    done
fi
echo "== $(date '+%H:%M:%S') report"
python3 -m memory_canvas.trust_curve_report --data "$data" "${report[@]}" --name "$split" --output-dir "$root/report"
echo "== $(date '+%H:%M:%S') done"
