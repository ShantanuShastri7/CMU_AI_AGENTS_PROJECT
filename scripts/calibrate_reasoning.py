"""Pick Sail's reasoning effort by matching reply length to Raj's pilot, never by accuracy.

Raj sent no reasoning option, so he ran on Fireworks' default. On Sail, GLM 5.3 Flash always
reasons and defaults to the longest setting. This runs his three handwritten pilot timelines
(not used in development or test) once per setting and prints only reply lengths, cut-off
replies and failures next to his archived pilot. Scores are not read.

    python3 scripts/calibrate_reasoning.py --env-file .env --output results/freshness/reasoning_calibration.json
"""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from memory_canvas.api import Cache, Client  # noqa: E402
from memory_canvas.config import load_config, load_env  # noqa: E402
from memory_canvas.metrics import latest_results  # noqa: E402
from memory_canvas.runner import run  # noqa: E402
from memory_canvas.tokens import TokenCounter  # noqa: E402

EFFORTS = (None, 'medium', 'low', 'minimal')  # None sends no option, as Raj did


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--env-file', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    load_env(args.env_file)
    archived = json.loads((ROOT / 'artifacts/retention-fireworks-glm53-flash-summary.json').read_text())
    raj = next(g for g in archived['groups'] if (g['condition'], g['category']) == ('C2', 'ALL'))
    out = {'target': {'source': "Raj's archived pilot, C2, same three timelines, Fireworks default",
                      'probes': raj['successful'], 'mean_reader_output_tokens': raj['mean_reader_output_tokens'],
                      'probes_cut_off': raj['truncated_answers']}, 'settings': {}}
    for effort in EFFORTS:
        label = effort or 'default (no option sent)'
        config = load_config(ROOT / 'configs/freshness/baseline.toml')
        config['experiment']['conditions'] = ['C2']
        config['budget'] = {'max_api_attempts': 200, 'max_reserved_tokens': 2000000}
        if effort:
            config['models']['reader']['extra_body']['reasoning_effort'] = effort
        run_dir = ROOT / f'runs/freshness/pilot-effort-{effort or "default"}'
        client = Client(Cache(ROOT / 'runs/freshness/cache-pilot.sqlite'), TokenCounter(), config['budget'])
        with redirect_stdout(io.StringIO()):
            run(config, ROOT / 'data/fixtures/retention_pilot.jsonl', run_dir, client=client, retry_errors=True)
        rows = latest_results(run_dir / 'results.jsonl')
        ok = [r for r in rows if r['status'] == 'ok']
        stores = [json.loads(p.read_text())['logical_ingest_usage'] for p in (run_dir / 'stores').glob('*.json')]
        out['settings'][label] = {
            'probes_ok': len(ok), 'probes_failed': len(rows) - len(ok),
            'mean_reader_output_tokens': mean(r['reader_usage']['output_tokens'] for r in ok) if ok else None,
            # A probe that needs a second call hit the 256-token cap and was retried at 4,096.
            'probes_cut_off': sum(r['reader_usage']['calls'] > 1 for r in ok),
            'extraction_calls': sum(s['calls'] for s in stores),
            'mean_extraction_output_tokens': (sum(s['output_tokens'] for s in stores)
                                              / max(1, sum(s['calls'] for s in stores))),
            'physical_attempts': client.attempts,
            'failures': sorted({r['error'][:120] for r in rows if r['status'] != 'ok'})}
        print(label, json.dumps(out['settings'][label]), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2) + '\n')
    print('target', json.dumps(out['target']))


if __name__ == '__main__':
    main()
