"""Calls, tokens and estimated cost of every Sail run under runs/freshness (replays cost nothing).

    python3 scripts/freshness_usage.py [--json OUT.json]

Prices are Sail's asap list prices from its /models endpoint on 2026-11-29. Tokens are the
provider's reported counts for successful requests; failed requests may also be billed.
"""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_PRICE, OUTPUT_PRICE = 0.11, 0.35  # dollars per million tokens
LIMIT_CALLS, LIMIT_DOLLARS = 10_000, 20.0

parser = argparse.ArgumentParser()
parser.add_argument('--json', type=Path)
args = parser.parse_args()
runs = {}
for path in sorted((ROOT / 'runs/freshness').rglob('invocations.jsonl')):
    rows = [json.loads(line) for line in path.read_text().split('\n') if line.strip()]
    calls = sum(r['physical_api_attempts'] for r in rows)
    if calls:
        runs[str(path.parent.relative_to(ROOT / 'runs/freshness'))] = {
            'attempts': calls,
            'input_tokens': sum(r['physical_success_usage']['input_tokens'] for r in rows),
            'output_tokens': sum(r['physical_success_usage']['output_tokens'] for r in rows),
            'seconds': round(sum(r['seconds'] for r in rows))}
total = {key: sum(r[key] for r in runs.values()) for key in ('attempts', 'input_tokens', 'output_tokens', 'seconds')}
total['estimated_dollars'] = round((total['input_tokens'] * INPUT_PRICE + total['output_tokens'] * OUTPUT_PRICE) / 1e6, 4)
for name, run in runs.items():
    print(f"{name:45s} {run['attempts']:5d} calls {run['input_tokens']:9d} in {run['output_tokens']:8d} out {run['seconds']:5d} s")
print(f"TOTAL {total['attempts']} calls (limit {LIMIT_CALLS}), {total['input_tokens']} in, {total['output_tokens']} out, "
      f"about ${total['estimated_dollars']:.2f} (limit ${LIMIT_DOLLARS:.0f}), {total['seconds']} s")
if args.json:
    args.json.write_text(json.dumps({'prices_per_million': {'input': INPUT_PRICE, 'output': OUTPUT_PRICE},
                                     'limits': {'calls': LIMIT_CALLS, 'dollars': LIMIT_DOLLARS},
                                     'runs': runs, 'total': total}, indent=2) + '\n')
