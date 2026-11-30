"""Choose N, the number of phase 4 test timelines per scenario, from measured development costs.

N per scenario gives 10N timelines and 50N probes per config. The estimate adds:
    - extraction once per prompt (E0 and E1)
    - planner calls once, because both R2 configs ask the same questions
    - the reader calls of all nine configs
    - two extra replicates of R0+E0 and R1+E1 on a quarter of the timelines
Each count comes from development, and is multiplied by development's ratio of attempts sent to
replies received. The planned speed is the lower of 4.3 attempts a second (the slowest step in phase
3's test at 64 workers) and 0.9 x 64 / L, where L is development's time per attempt (busy seconds /
attempts). The official replays are scaled from development. The choice is the largest N in 30, 20
and 10 whose estimated test time is at most 4 hours, and whose calls and cost, added to what phase 4
has already used, stay under 40,000 calls and $15. Nothing here reads a score.

    python3 scripts/pipeline_size.py --root runs/pipeline_fix/development-r2 \\
        --earlier runs/pipeline_fix/development-r1 --output results/pipeline_fix/sizing.json

--root is the official development run. Runs given with --earlier were stopped before it. Their
attempts and time also count toward the speed and the ratio of attempts to replies.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from memory_canvas.metrics import latest_results, read_results  # noqa: E402
from memory_canvas.pipeline_report import CONFIGS, REPLICATED  # noqa: E402
from trust_curve_usage import INPUT_PRICE, OUTPUT_PRICE  # noqa: E402

SIZES, MAX_HOURS, CAP_CALLS, CAP_DOLLARS = (30, 20, 10), 4.0, 40_000, 15.0
TEST_WORKERS, MARGIN, SLOWEST_PHASE3_STEP = 64, 0.9, 4.3
SCENARIOS, PROBES = 10, 5  # per timeline: five probes
KEYS = {'attempts': 'calls', 'input_tokens': 'input_tokens', 'output_tokens': 'output_tokens'}


def mean_usage(usages: list[dict]) -> dict:
    return {key: sum(u[name] for u in usages) / len(usages) for key, name in KEYS.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, required=True, help='The official development run folder')
    parser.add_argument('--earlier', type=Path, action='append', default=[], help='A stopped development run folder')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

    # Each entry in invocations.jsonl is one session of a piece or an official run, including reruns.
    roots = [args.root, *args.earlier]
    pieces = [i for root in roots for config in CONFIGS
              for p in (root / 'warm' / config).glob('shard-*/invocations.jsonl') for i in read_results(p)]
    official = [i for root in roots for config in CONFIGS for i in read_results(root / config / 'invocations.jsonl')]
    replays = [i for config in CONFIGS for i in read_results(args.root / config / 'invocations.jsonl')]
    attempts, busy = (sum(i[key] for i in pieces) for key in ('physical_api_attempts', 'seconds'))
    seconds_per_attempt = busy / attempts
    from_development = MARGIN * TEST_WORKERS / seconds_per_attempt
    rate = min(SLOWEST_PHASE3_STEP, from_development)

    reader, planner, extraction, timelines, stores = {}, None, {}, 0, {}
    for config, options in CONFIGS.items():
        rows = latest_results(args.root / config / 'results.jsonl')
        reader[config] = mean_usage([r['reader_usage'] for r in rows])
        if options.get('planner') == 'llm' and planner is None:
            planner = mean_usage([r['planner_usage'] for r in rows])
        prompt = options.get('extraction_prompt', 'default')
        if prompt not in extraction:
            stores[prompt] = [json.loads(p.read_text()) for p in (args.root / config / 'stores').glob('*.json')]
            extraction[prompt] = mean_usage([s['logical_ingest_usage'] for s in stores[prompt]])
        timelines = len(rows) // PROBES
    # Planner calls and extraction are the same in every config that uses them, so each was sent once.
    returned = (sum(u['attempts'] for u in reader.values()) + planner['attempts']) * timelines * PROBES
    returned += sum(u['attempts'] for u in extraction.values()) * timelines
    sent = attempts + sum(i['physical_api_attempts'] for i in official)
    overhead = max(1.0, sent / returned)
    serial_seconds = sum(i['seconds'] for i in replays)
    usage_file = args.root / 'usage_now.json'
    subprocess.run([sys.executable, str(ROOT / 'scripts/trust_curve_usage.py'), '--runs', str(args.root.parent),
                    '--json', str(usage_file)], check=True, stdout=subprocess.DEVNULL)
    used = json.loads(usage_file.read_text())['total']

    def estimate(n: int) -> dict:
        count = SCENARIOS * n
        probes = PROBES * count
        totals = {}
        for key in KEYS:
            totals[key] = (count * sum(u[key] for u in extraction.values()) + probes * planner[key]
                           + probes * sum(u[key] for u in reader.values())
                           + 2 * probes / 4 * sum(reader[config][key] for config in REPLICATED))
        totals['attempts'] *= overhead
        # Each replicate run replays three replicates on a quarter of the probes.
        replay = serial_seconds * count / timelines * (1 + len(REPLICATED) * 3 / 4 / len(CONFIGS))
        hours = (totals['attempts'] / rate + replay) / 3600
        cost = (totals['input_tokens'] * INPUT_PRICE + totals['output_tokens'] * OUTPUT_PRICE) / 1e6
        fits = {'time': hours <= MAX_HOURS, 'calls': used['attempts'] + totals['attempts'] < CAP_CALLS,
                'cost': used['estimated_dollars'] + cost < CAP_DOLLARS}
        return {'N': n, 'timelines': count, 'probes_per_config': probes, 'calls': round(totals['attempts']),
                'cost_dollars': round(cost, 2), 'hours': round(hours, 2), 'fits': fits, 'fits_all': all(fits.values())}

    estimates = [estimate(n) for n in SIZES]
    chosen = next((e for e in estimates if e['fits_all']), None)
    out = {'limits': {'hours': MAX_HOURS, 'calls': CAP_CALLS, 'dollars': CAP_DOLLARS},
           'already_used': {k: used[k] for k in ('attempts', 'estimated_dollars')},
           'speed': {'development_attempts': attempts, 'development_seconds_per_attempt': round(seconds_per_attempt, 2),
                     'test_workers': TEST_WORKERS, 'safety_margin': MARGIN,
                     'attempts_per_second_from_development': round(from_development, 3),
                     'slowest_phase3_step_at_64_workers': SLOWEST_PHASE3_STEP,
                     'planned_attempts_per_second': round(rate, 3)},
           'development_timelines': timelines, 'development_replay_seconds': round(serial_seconds, 1),
           'attempts_per_returned_attempt': round(overhead, 4),
           'reader_per_probe': reader, 'planner_per_probe': planner, 'extraction_per_timeline': extraction,
           'estimates': estimates, 'chosen': chosen}
    args.output.write_text(json.dumps(out, indent=2) + '\n')
    for e in estimates:
        missed = ', '.join(k for k, ok in e['fits'].items() if not ok)
        print(f"N={e['N']}: {e['timelines']} timelines, about {e['calls']:,} calls, ${e['cost_dollars']:.2f}, "
              f"{e['hours']:.2f} h -> {'fits' if e['fits_all'] else 'over the limit on ' + missed}")
    print('chosen:', chosen and chosen['N'])
    return 0 if chosen else 1


if __name__ == '__main__':
    sys.exit(main())
