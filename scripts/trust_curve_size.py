"""Choose N, the number of test stories per kind, from measured development throughput.

N per kind gives 12N main stories (7 probes each) and 4N follow-up stories (2 probes each): 92N
probes per version and 100N messages to extract. Seven versions run once. Baseline, status and
status_hint also get two more replicates on a random quarter of the stories. Attempts per request
and tokens per attempt come from the development runs, separately for extraction and for each
version. Throughput comes from the development step given with --throughput-step, run at the
worker count the test will use. It is workers x attempts / busy seconds, less 10%. In a short step
many workers end up waiting for the last stories, so attempts per second of wall time would
understate a long run. Serial time (the official replays and
reports) is scaled from development. The choice is the largest N in 100, 80, 60 and 40 whose estimated
test time is at most 5 hours and whose calls and cost, added to what phase 3 has already used,
stay under the caps. Nothing here reads a score.

    python3 scripts/trust_curve_size.py --root runs/trust_curve/development-r1 \\
        --throughput-step NAME --output results/trust_curve/sizing.json
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from memory_canvas.metrics import read_results  # noqa: E402
from memory_canvas.trust_curve_report import REPLICATED  # noqa: E402
from memory_canvas.variants import ACTION_VARIANTS  # noqa: E402
from trust_curve_usage import CAP_CALLS, CAP_DOLLARS, INPUT_PRICE, OUTPUT_PRICE  # noqa: E402

SIZES, MAX_HOURS, MARGIN = (100, 80, 60, 40), 5.0, 0.9
DEV_PROBES, DEV_MESSAGES = 500, 640  # per version; and stay, filler, dog and follow-up messages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--throughput-step', required=True,
                        help='A warm folder name under --root/scale whose rate the test will run at')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    scale = args.root / 'scale'

    def step(name):
        return json.loads((scale / name / 'warm_summary.json').read_text())

    steps = {p.parent.name: json.loads(p.read_text()) for p in sorted(scale.glob('*/warm_summary.json'))}
    measured = step(args.throughput_step)
    rate = MARGIN * measured['workers'] * measured['attempts'] / measured['busy_seconds']
    # Extraction attempts and tokens are in baseline's shard stores and runs; reader ones in each version's rows.
    per_version, extraction = {}, {'attempts': 0, 'input_tokens': 0, 'output_tokens': 0}
    for version in ACTION_VARIANTS:
        rows = read_results(args.root / version / 'results.jsonl')
        usage = [r['reader_usage'] for r in rows]
        per_version[version] = {'attempts': sum(u['calls'] for u in usage) / DEV_PROBES,
                                'input_tokens': sum(u['input_tokens'] for u in usage) / DEV_PROBES,
                                'output_tokens': sum(u['output_tokens'] for u in usage) / DEV_PROBES}
    for path in (args.root / 'baseline/stores').glob('*.json'):
        usage = json.loads(path.read_text())['logical_ingest_usage']
        extraction['attempts'] += usage['calls']
        extraction['input_tokens'] += usage['input_tokens']
        extraction['output_tokens'] += usage['output_tokens']
    extraction = {k: v / DEV_MESSAGES for k, v in extraction.items()}
    # Attempts that returned nothing (errors and network retries) are in the shard totals only.
    sent = sum(steps[v]['attempts'] for v in ACTION_VARIANTS)
    returned = sum(p['attempts'] for p in per_version.values()) * DEV_PROBES + extraction['attempts'] * DEV_MESSAGES
    overhead = max(1.0, sent / returned)
    serial = sum(sum(r['seconds'] for r in read_results(args.root / v / 'invocations.jsonl')) for v in ACTION_VARIANTS)
    used = json.loads(subprocess.run([sys.executable, str(ROOT / 'scripts/trust_curve_usage.py'), '--json',
                                      str(args.root / 'usage_now.json')], capture_output=True, text=True, check=True) and
                      (args.root / 'usage_now.json').read_text())['total']

    estimates = []
    for n in SIZES:
        probes, totals = 92 * n, {'attempts': 0.0, 'input_tokens': 0.0, 'output_tokens': 0.0}
        for key in totals:
            totals[key] += 100 * n * extraction[key]
            totals[key] += sum(probes * per_version[v][key] for v in ACTION_VARIANTS)
            totals[key] += sum(2 * probes / 4 * per_version[v][key] for v in REPLICATED)
            totals[key] *= overhead if key == 'attempts' else 1
        hours = (totals['attempts'] / rate + serial * probes / DEV_PROBES
                 * (1 + len(REPLICATED) * 3 / 4 / len(ACTION_VARIANTS))) / 3600
        cost = (totals['input_tokens'] * INPUT_PRICE + totals['output_tokens'] * OUTPUT_PRICE) / 1e6
        fits = {'time': hours <= MAX_HOURS, 'calls': used['attempts'] + totals['attempts'] < CAP_CALLS,
                'cost': used['estimated_dollars'] + cost < CAP_DOLLARS}
        estimates.append({'N': n, 'stories': 16 * n, 'probes_per_version': probes,
                          'calls': round(totals['attempts']), 'cost_dollars': round(cost, 2),
                          'hours': round(hours, 2), 'fits': fits, 'fits_all': all(fits.values())})
    chosen = next((e['N'] for e in estimates if e['fits_all']), None)
    out = {'limits': {'hours': MAX_HOURS, 'calls': CAP_CALLS, 'dollars': CAP_DOLLARS},
           'already_used': {k: used[k] for k in ('attempts', 'estimated_dollars')},
           'throughput_step': args.throughput_step, 'throughput': measured,
           'planned_attempts_per_second': round(rate, 3), 'safety_margin': MARGIN,
           'development_steps': steps, 'attempts_per_returned_attempt': round(overhead, 4),
           'development_serial_seconds': round(serial, 1),
           'per_probe': {v: {k: round(x, 4) for k, x in p.items()} for v, p in per_version.items()},
           'per_extracted_message': {k: round(x, 4) for k, x in extraction.items()},
           'estimates': estimates, 'chosen_N': chosen,
           'note': 'If no N fits, the brief says to drop the day-3 and day-14 probes.'}
    args.output.write_text(json.dumps(out, indent=2) + '\n')
    for e in estimates:
        print(f"N={e['N']:3d}: {e['stories']:5d} stories, about {e['calls']:7,d} calls, ${e['cost_dollars']:.2f}, "
              f"{e['hours']:.2f} h -> {'fits' if e['fits_all'] else 'does not fit: ' + ', '.join(k for k, ok in e['fits'].items() if not ok)}")
    print('chosen N:', chosen)
    return 0 if chosen else 1


if __name__ == '__main__':
    sys.exit(main())
