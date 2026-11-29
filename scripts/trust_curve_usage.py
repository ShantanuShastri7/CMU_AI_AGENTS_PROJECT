"""Calls, tokens and estimated cost of every phase 3 run under runs/trust_curve, against the caps.

    python3 scripts/trust_curve_usage.py [--check] [--json OUT.json]

Counts every attempt, including retries and failed requests. --check fails (exit 1) once either
cap is reached, which stops run_trust_curve.sh. Prices are Sail's asap list prices from its model
catalog on 2026-11-29. Tokens are the provider's counts for successful requests, so this is an
estimate, not a bill.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / 'runs/trust_curve'
INPUT_PRICE, OUTPUT_PRICE = 0.11, 0.35  # dollars per million tokens
CAP_CALLS, CAP_DOLLARS = 150_000, 30.0


def dollars(run):
    return (run['input_tokens'] * INPUT_PRICE + run['output_tokens'] * OUTPUT_PRICE) / 1e6


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--json', type=Path)
    args = parser.parse_args()
    stages = defaultdict(lambda: {'attempts': 0, 'input_tokens': 0, 'output_tokens': 0})
    for path in sorted(RUNS.rglob('invocations.jsonl')):
        stage = path.relative_to(RUNS).parts[0]
        for line in path.read_text().split('\n'):
            if line.strip():
                row = json.loads(line)
                stages[stage]['attempts'] += row['physical_api_attempts']
                for key in ('input_tokens', 'output_tokens'):
                    stages[stage][key] += row['physical_success_usage'][key]
    stages = {name: run for name, run in stages.items() if run['attempts']}
    total = {key: sum(run[key] for run in stages.values()) for key in ('attempts', 'input_tokens', 'output_tokens')}
    for name, run in [*stages.items(), ('TOTAL', total)]:
        run['estimated_dollars'] = round(dollars(run), 4)
        print(f"{name:28s} {run['attempts']:7d} calls {run['input_tokens']:11d} in {run['output_tokens']:10d} out "
              f"${run['estimated_dollars']:.2f}")
    print(f'caps: {CAP_CALLS:,} calls, ${CAP_DOLLARS:.0f}')
    if args.json:
        args.json.write_text(json.dumps({'prices_per_million': {'input': INPUT_PRICE, 'output': OUTPUT_PRICE},
                                         'caps': {'calls': CAP_CALLS, 'dollars': CAP_DOLLARS},
                                         'stages': stages, 'total': total}, indent=2) + '\n')
    if args.check and (total['attempts'] >= CAP_CALLS or total['estimated_dollars'] >= CAP_DOLLARS):
        print('CAP REACHED: no further calls', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
