"""Exploratory diagnostics for the confirm-before-trust runs (written after the test results were seen).

Counts, per variant and arm, how often the reader abstained ("I don't know"), gave the old value or
gave the new value, and splits silent-expiration items by whether an old-value alias appears in the
memory text the reader was actually shown. Replicate 0 only. Descriptive; no tests or corrections.

    python3 -m memory_canvas.cbt_diagnostics --probes P --output OUT.csv --se=VARIANT=RUN_DIR ... --lme=VARIANT=RUN_DIR ...
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from .expiration import any_alias, load_probes
from .metrics import read_results

FIELDS = ['set', 'variant', 'arm', 'old_value_in_shown_memory', 'n', 'i_dont_know', 'old_value_only',
          'new_value_only', 'both_values', 'other', 'judged_correct', 'actions']


def abstained(text: str) -> bool:
    return text.strip().lower().startswith("i don't know")


def shown_text(row: dict) -> str:
    """Record texts from the saved contexts (blocks are JSON objects separated by blank lines)."""
    parts = []
    for context in row.get('retrieved_contexts') or []:
        for block in context.split('\n\n'):
            try:
                record = json.loads(block)
                parts.append(record.get('text', '') if isinstance(record, dict) else block)
            except json.JSONDecodeError:
                parts.append(block)
    return '\n'.join(parts)


def rows_of(run_dir: str) -> list[dict]:
    return [r for r in read_results(Path(run_dir) / 'results.jsonl') if r.get('replicate', 0) == 0]


def diagnose(se: dict[str, str], lme: dict[str, str], probes: dict[str, dict]) -> list[dict]:
    out = []
    for variant, run_dir in se.items():
        cells = defaultdict(Counter)
        actions = defaultdict(Counter)
        for row in rows_of(run_dir):
            probe = probes[row['question_id']]
            arm = probe['arm']
            shown = any_alias(shown_text(row), probe['old_answers']) if probe.get('old_answers') else None
            text = row['prediction']
            old = bool(probe.get('old_answers')) and any_alias(text, probe['old_answers'])
            new = any_alias(text, probe.get('new_answers') or [])
            label = ('i_dont_know' if abstained(text) else 'both_values' if old and new else
                     'old_value_only' if old else 'new_value_only' if new else 'other')
            for key in ((arm, 'all'), (arm, str(shown))):
                cells[key][label] += 1
                actions[key][row.get('action', 'ANSWER')] += 1
        for (arm, shown), counts in sorted(cells.items()):
            out.append({'set': 'silent_expiration', 'variant': variant, 'arm': arm,
                        'old_value_in_shown_memory': shown, 'n': sum(counts.values()),
                        **{f: counts[f] for f in FIELDS[5:10]}, 'judged_correct': '',
                        'actions': json.dumps(dict(actions[(arm, shown)]), sort_keys=True)})
    for variant, run_dir in lme.items():
        judge_file = Path(run_dir) / 'judgments.jsonl'
        judged = ({(r['question_id'], r.get('replicate', 0)): r.get('score') for r in read_results(judge_file)}
                  if judge_file.exists() else {})
        counts, acts, correct = defaultdict(Counter), defaultdict(Counter), defaultdict(float)
        for row in rows_of(run_dir):
            group = 'abstention' if row['question_id'].endswith('_abs') else 'answerable'
            for key in ('ALL', group):
                counts[key]['i_dont_know' if abstained(row['prediction']) else 'other'] += 1
                acts[key][row.get('action', 'ANSWER')] += 1
                correct[key] += judged.get((row['question_id'], 0)) or 0
        for key in ('ALL', 'answerable', 'abstention'):
            out.append({'set': 'longmemeval', 'variant': variant, 'arm': key, 'old_value_in_shown_memory': '',
                        'n': sum(counts[key].values()), 'i_dont_know': counts[key]['i_dont_know'],
                        'old_value_only': '', 'new_value_only': '', 'both_values': '', 'other': counts[key]['other'],
                        'judged_correct': correct[key] if judged else '',
                        'actions': json.dumps(dict(acts[key]), sort_keys=True)})
    return out


def pairs(values: list[str] | None) -> dict[str, str]:
    result = {}
    for value in values or []:
        variant, _, run_dir = value.partition('=')
        if not run_dir:
            raise SystemExit(f'Expected VARIANT=RUN_DIR, got {value}')
        result[variant] = run_dir
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--probes', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--se', action='append')
    parser.add_argument('--lme', action='append')
    args = parser.parse_args(argv)
    rows = diagnose(pairs(args.se), pairs(args.lme), load_probes(args.probes))
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, 'w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({'output': args.output, 'rows': len(rows)}))


if __name__ == '__main__':
    main()
