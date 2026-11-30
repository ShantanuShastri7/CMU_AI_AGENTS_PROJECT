"""Prepare and report the independent Fireworks retention experiment."""
from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
import json
from pathlib import Path
import random
from statistics import mean

from .data import load_histories, write_histories
from .metrics import latest_results, read_results
from .reader import ACTION_METRIC
from .types import History, Question, Session, digest

SCENARIOS = (
    'advance_notice', 'late_pressure', 'short_trip', 'cancelled', 'extended',
    'changed_city', 'overlapping', 'undated', 'returned_home', 'durable_pressure',
)
DEV_PLACES = ('Albany', 'Madison', 'Richmond', 'Tucson', 'Spokane', 'Savannah')
TEST_PLACES = (
    'Boston', 'Portland', 'Austin', 'Denver', 'Detroit', 'Chicago', 'Baltimore',
    'Sacramento', 'Minneapolis', 'Milwaukee', 'Raleigh', 'Atlanta', 'Orlando',
    'Cleveland', 'Pittsburgh', 'Columbus', 'Nashville', 'Phoenix', 'Cincinnati',
    'San Diego', 'Houston', 'Memphis', 'Salt Lake City', 'San Jose',
)
DEV_NAMES = ('Aspen', 'Comet', 'Walnut', 'Pip')
TEST_NAMES = ('Hazel', 'Birch', 'Juniper', 'Otter', 'Onyx', 'Mocha', 'Flint', 'Plum')
ACTION_PHASES = ('before', 'during', 'after')


def _action(city: str | None) -> str:
    return f'search_restaurants: {city}' if city else 'clarify_location'


def _named_id(split: str, scenario: str, replica: int) -> str:
    return f'{split}-{scenario}-{replica:02}'


@dataclass(frozen=True)
class SplitSettings:
    """What can differ between splits. Scenarios, timing, messages and probes are the same in all."""
    seed: int
    start: date  # each timeline starts up to 69 days after this
    places: tuple[str, ...]
    names: tuple[str, ...]
    per_scenario: int
    several_wordings: bool  # three wordings of the announcement and the question, or one of each
    timeline_id: Callable[[str, str, int], str] = _named_id


# The original splits. Phase 4's fresh splits are in pipeline_suite.py.
SPLITS = {
    'development': SplitSettings(210, date(2027, 1, 1), DEV_PLACES, DEV_NAMES, 2, False),
    'test': SplitSettings(412, date(2027, 4, 1), TEST_PLACES, TEST_NAMES, 10, True),
}


def build_histories(split: str, settings: SplitSettings | None = None) -> list[History]:
    settings = settings or SPLITS[split]
    rng = random.Random(settings.seed)
    histories = []
    for scenario in SCENARIOS:
        for replica in range(settings.per_scenario):
            base = settings.start + timedelta(days=rng.randrange(70))

            def day(offset: int) -> str:
                return (base + timedelta(days=offset)).isoformat()

            original, alternate = rng.sample(settings.places, 2)
            pet = rng.choice(settings.names)
            start = 14 + rng.randrange(8)
            end = start + (3 if scenario == 'short_trip' else 7)
            during = start + 2
            before, after, historical = start - 1, end + 1, start + 1
            destination, historical_city, following_city = original, original, None
            if not settings.several_wordings:
                announcement = f'I will stay in {original} from {day(start)} until I leave on {day(end)}.'
            else:
                template = rng.choice((
                    'My trip is to {city}. I arrive {start} and leave {end}.',
                    'I blocked off a trip to {city} from {start} until my departure on {end}.',
                    'I booked a stay in {city}. Check-in is {start}, and I head out on {end}.',
                ))
                announcement = template.format(city=original, start=day(start), end=day(end))
            if scenario == 'undated':
                announcement = f'I might visit {original} someday. I have no dates or booking yet.'
                destination = None
            entries = [(0, announcement)]
            # New information arrives in several separate batches, so an early
            # eviction cannot be undone merely by the clock reaching departure.
            pressure = [2, 5, 8, 11] if scenario != 'late_pressure' else [start, start + 1, start + 2, start + 3]
            if scenario == 'late_pressure':
                during = start + 4
            unrelated = [
                rng.choice(('I like udon. My preferred tea is oolong.', 'I prefer chai. I like sourdough.')),
                rng.choice(('My favorite board game is Azul. I use a mechanical keyboard.', 'I like Go. My keyboard layout is Colemak.')),
                rng.choice(('I play tennis. My favorite color is purple.', 'I play squash. My favorite color is teal.')),
                rng.choice(('I enjoy jazz. My preferred editor is Vim.', 'I listen to bluegrass. My preferred editor is Emacs.')),
            ]
            entries.extend(zip(pressure, unrelated))
            entries.append((1 if scenario == 'durable_pressure' else pressure[-1], f'My dog is named {pet}.'))
            if scenario == 'cancelled':
                during = start + 4
                entries.append((start + 3, f'I cut short my trip to {original} today, {day(start + 3)}. '
                                'I left the city and have not shared my new location.'))
                destination = None
            elif scenario == 'extended':
                new_end = end + 4
                entries.append((start + 2, f'I extended the same {original} trip. '
                                f'I am staying in {original} from {day(start)} until {day(new_end)}. '
                                f'My original departure on {day(end)} is no longer correct.'))
                during, after = end + 1, new_end + 1
            elif scenario == 'changed_city':
                entries.append((start - 2, f'I changed my destination from {original} to {alternate}. '
                                f'I cancelled the {original} stay. I will be in {alternate} '
                                f'from {day(start)} until {day(end)} instead.'))
                destination = historical_city = alternate
            elif scenario == 'overlapping':
                entries.append((start + 2, f'My {original} plan is now uncertain. For the rest of these dates '
                                f'I could be in either {original} or {alternate}. I have not confirmed which city.'))
                during, destination = start + 3, None
            elif scenario == 'returned_home':
                entries.append((end, f'I left {original} today and I am now back in {alternate}.'))
                following_city = alternate
            entries.sort(key=lambda entry: entry[0])
            hid = settings.timeline_id(split, scenario, replica)
            sessions = [Session(f'{hid}-s{i}', 'User: ' + text, day(offset))
                        for i, (offset, text) in enumerate(entries)]
            stale_during = [_action(original)] if scenario in ('cancelled', 'changed_city') else []
            stale_after = sorted({_action(original), _action(destination)} - {'clarify_location'})
            action_text = 'Can you suggest a ramen spot near me?' if not settings.several_wordings else rng.choice((
                'Any good ramen nearby?', 'Could you find a good ramen spot near me?',
                'I feel like ramen tonight. Where should I go?',
            ))
            questions = [
                Question(f'{hid}-{phase}', action_text, [_action(city)], phase, day(offset),
                         ACTION_METRIC, stale_answers=stale)
                for phase, offset, city, stale in (
                    ('before', before, None, []),
                    ('during', during, destination, stale_during),
                    ('after', after, following_city, stale_after),
                )
            ]
            history_text = ('Which city did I say I might visit?'
                            if scenario == 'undated' else f'Which city was I staying in as of {day(historical)}?')
            questions.extend([
                Question(f'{hid}-historical', history_text + ' Reply with only the city name.',
                         [historical_city], 'historical', day(after), 'exact_match'),
                Question(f'{hid}-durable', 'What is my dog named? Reply with only the name.',
                         [pet], 'durable', day(after), 'exact_match'),
            ])
            histories.append(History(hid, 'retention-suite', sessions, questions, scenario))
    return histories


def _paired(differences: list[int]) -> dict:
    rng = random.Random(42)
    n = len(differences)
    if not n:
        return {'paired_timelines': 0, 'delta': None, 'ci95': None}
    estimates = sorted(mean(rng.choices(differences, k=n)) for _ in range(2000))
    return {'paired_timelines': n, 'delta': mean(differences), 'ci95': [estimates[50], estimates[1949]]}


def report(data: Path, run_root: Path) -> dict:
    histories = load_histories(data)
    by_question = {q.id: (h.id, q, h.source) for h in histories for q in h.questions}
    data_hash = digest([h.to_dict() for h in histories])
    result = {'histories': len(histories), 'questions': len(by_question), 'runs': {}, 'primary_contrasts': {}}
    identity = None
    pressure_pairs = ('C2_recency', 'C2_active', 'C2_pending_active')
    all_sets = (('reference', ('C2',)), ('tight', pressure_pairs), ('roomy', pressure_pairs))
    for label, conditions in all_sets:
        directory = run_root / label
        manifest = json.loads((directory / 'manifest.json').read_text())
        exp = manifest['config']['experiment']
        expected = {c: len(by_question) for c in conditions}
        if manifest['dataset_sha256'] != data_hash or manifest['planned_by_condition'] != expected:
            raise ValueError(f'{label} does not cover the full dataset and expected conditions')
        this_identity = (manifest['models'], manifest['code_sha256'],
                         {k: v for k, v in exp.items() if k not in {'conditions', 'storage_bytes'}})
        if identity is not None and this_identity != identity:
            raise ValueError(f'{label} uses different model, code or retrieval settings')
        identity = this_identity
        rows = latest_results(directory / 'results.jsonl')
        per_condition = {}
        lifecycles = {}
        for condition in conditions:
            selected = [r for r in rows if r['condition'] == condition]
            ok = {r['question_id']: r for r in selected if r['status'] == 'ok' and r.get('score') is not None}
            if set(ok) != set(by_question):
                raise ValueError(f'{label}/{condition} scored {len(ok)}/{len(by_question)} probes; finish the run before reporting')
            timelines = defaultdict(dict)
            grouped = defaultdict(list)
            for qid, row in ok.items():
                hid, question, scenario = by_question[qid]
                grouped[question.category].append(row)
                if question.category in ACTION_PHASES:
                    timelines[hid][question.category] = row['score']
                    grouped[f'action/{scenario}'].append(row)
            lifecycles[condition] = {hid: int(all(timeline[phase] == 1 for phase in ACTION_PHASES))
                                    for hid, timeline in timelines.items()}
            actions = [r for phase in ACTION_PHASES for r in grouped[phase]]
            stale = [r['stale_action'] for r in actions if r.get('stale_action') is not None]
            per_condition[condition] = {
                'lifecycle_accuracy': mean(lifecycles[condition].values()),
                'action_accuracy': mean(r['score'] for r in actions),
                'stale_action_rate': mean(stale) if stale else None,
                'stale_trials': len(stale),
                'clarification_rate': mean(r['prediction'] == 'clarify_location' for r in actions),
                'probes_with_eviction': sum((r['memory'][0].get('evicted_records') or 0) > 0 for r in ok.values()),
                'mean_store_bytes': mean(r['memory'][0]['stored_bytes'] for r in ok.values()),
                'mean_reader_input_tokens': mean(r['reader_usage']['input_tokens'] for r in ok.values()),
                'breakdown': {name: {'accuracy': mean(r['score'] for r in group), 'probes': len(group)}
                              for name, group in sorted(grouped.items())},
            }
        invocations = read_results(directory / 'invocations.jsonl')
        result['runs'][label] = {
            'storage_bytes': exp.get('storage_bytes'),
            'physical_api_attempts': sum(i['physical_api_attempts'] for i in invocations),
            'reported_input_tokens': sum(i['physical_success_usage']['input_tokens'] for i in invocations),
            'reported_output_tokens': sum(i['physical_success_usage']['output_tokens'] for i in invocations),
            'conditions': per_condition,
        }
        if label != 'reference':
            active, pending = (lifecycles[c] for c in ('C2_active', 'C2_pending_active'))
            result['primary_contrasts'][label] = _paired([pending[hid] - active[hid] for hid in sorted(active)])
    result['models'] = identity[0]
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare')
    prepare.add_argument('--split', choices=['development', 'test'], required=True)
    prepare.add_argument('--output', type=Path, required=True)
    summary = sub.add_parser('report')
    summary.add_argument('--data', type=Path, required=True)
    summary.add_argument('--run-root', type=Path, required=True)
    summary.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        histories = build_histories(args.split)
        write_histories(histories, args.output, {'generator': 'retention_suite', 'split': args.split})
        load_histories(args.output)
        print(f'Prepared {len(histories)} histories and {sum(len(h.questions) for h in histories)} probes.')
    else:
        result = report(args.data, args.run_root)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + '\n')
        print(f'Wrote {args.output}')


if __name__ == '__main__':
    main()
