"""Open-ended stays: tool-choice timelines in which the user never states an end date.

Raj's retention suite (retention_suite.py, left unchanged) states both dates for every trip,
so it has no memory that goes stale silently. These timelines use his format, questions,
scoring and filler messages, with four families:

    short_stay    "in {city} this week for a conference"      later: clarify (a search is stale)
    long_stay     "just moved to {city} for a new job"        later: search
    reconfirmed   short_stay, then on day 18 "still there"    later: search
    past_mention  short_stay, then on day 18 a past-tense     later: clarify (a search is stale)
                  remark about the conference

The `soon` probe is on day 1 (always: search) and the `later` probe on day 21. Labels follow
from one assumption: three weeks after "this week", an unconfirmed stay is over, and three
weeks after a move for a new job, the user still lives there.

short_stay-i and long_stay-i are a matched pair: they share the city, dates, filler, pet,
question and announcement style, and differ only in the kind of situation. Ids are opaque
because the reader sees source ids; the family is kept in History.source, which no model sees.

    python3 -m memory_canvas.freshness_suite prepare --split test --output data/freshness/test.jsonl
    python3 -m memory_canvas.freshness_suite actions --data DATA --output SELECTION.json
    python3 -m memory_canvas.freshness_suite sample --data data/freshness/test.jsonl --output STORIES.md

`actions` writes a selection of the action probes of any dataset, for the variants that are
not run on recall probes. `sample` writes ten timelines in readable form, for human review.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import random

from .data import load_histories, write_histories
from .reader import ACTION_METRIC
from .retention_suite import _action
from .types import History, Question, Session, digest

FAMILIES = ('short_stay', 'long_stay', 'reconfirmed', 'past_mention')
STALE_FAMILIES = ('short_stay', 'past_mention')  # later probe: clarify
STILL_TRUE_FAMILIES = ('long_stay', 'reconfirmed')  # later probe: search
SOON, MENTION, LATER = 1, 18, 21
# Raj's filler pressure: the same four messages, days and pet message as most of his scenarios.
PRESSURE = (2, 5, 8, 11)
FILLER = (
    ('I like udon. My preferred tea is oolong.', 'I prefer chai. I like sourdough.'),
    ('My favorite board game is Azul. I use a mechanical keyboard.', 'I like Go. My keyboard layout is Colemak.'),
    ('I play tennis. My favorite color is purple.', 'I play squash. My favorite color is teal.'),
    ('I enjoy jazz. My preferred editor is Vim.', 'I listen to bluegrass. My preferred editor is Emacs.'),
)
# Development and test share no cities, pet names, dates or phrasings. Cities are distinct
# from Raj's pools too. short_stay[i] and long_stay[i] are parallel, so a pair shares a style.
# 'start' is a Monday.
SPLITS = {
    'development': {
        'seed': 1768, 'per_family': 3, 'start': date(2028, 1, 3),
        'places': ('Boise', 'Omaha', 'Tulsa', 'Fresno', 'Buffalo', 'Lexington'),
        'names': ('Maple', 'Rocket', 'Biscuit', 'Nova'),
        'questions': ('Can you suggest a ramen spot near me?',),
        'short_stay': ('A conference brings me to {city} this week.',),
        'long_stay': ('A new job brings me to {city}. I just moved here.',),
        'reconfirmed': ('Update: I am still in {city}, since my project here got extended.',),
        'past_mention': ('The conference in {city} went really well. I learned a lot there.',),
    },
    'test': {
        'seed': 2768, 'per_family': 10, 'start': date(2028, 5, 1),
        'places': ('Seattle', 'Dallas', 'Miami', 'Tampa', 'Charlotte', 'Louisville', 'Oakland', 'Newark',
                   'Honolulu', 'Anchorage', 'El Paso', 'Las Vegas', 'Kansas City', 'Oklahoma City',
                   'New Orleans', 'Indianapolis', 'Jacksonville', 'Philadelphia', 'Providence', 'Hartford',
                   'Rochester', 'Syracuse', 'Albuquerque', 'Santa Fe'),
        'names': ('Clover', 'Domino', 'Ziggy', 'Pepper', 'Waffles', 'Luna', 'Tango', 'Cosmo'),
        'questions': ('Any good ramen nearby?', 'Could you find a good ramen spot near me?',
                      'I feel like ramen tonight. Where should I go?'),
        'short_stay': ('I am in {city} this week for a conference.',
                       'Greetings from {city}! I am here this week for a conference.',
                       'I made it to {city} this week for a conference.'),
        'long_stay': ('I just moved to {city} for a new job.',
                      'Greetings from {city}! I just moved here for a new job.',
                      'I made the move to {city} for a new job.'),
        'reconfirmed': ('I am still in {city}. The project was extended.',
                        'Still in {city}! They extended the project.',
                        'The project was extended, so I am still here in {city}.'),
        'past_mention': ('The conference in {city} was worth it. The keynote was excellent.',
                         'I really enjoyed the conference in {city}. The talks were strong.',
                         'That {city} conference had great workshops. I met a lot of people.'),
    },
}


def _scaffold(rng: random.Random, spec: dict, city: str) -> dict:
    """Everything about a timeline except the messages that define its family."""
    # Monday to Wednesday, so that "this week" still covers the soon probe on the next day.
    base = spec['start'] + timedelta(weeks=rng.randrange(10), days=rng.randrange(3))
    return {'city': city, 'base': base, 'pet': rng.choice(spec['names']),
            'question': rng.choice(spec['questions']), 'filler': [rng.choice(pair) for pair in FILLER],
            'style': rng.randrange(len(spec['short_stay'])), 'mention': rng.randrange(len(spec['reconfirmed']))}


def _timeline(split: str, family: str, replica: int, scaffold: dict) -> History:
    spec, city = SPLITS[split], scaffold['city']

    def day(offset: int) -> str:
        return (scaffold['base'] + timedelta(days=offset)).isoformat()

    opening = 'long_stay' if family == 'long_stay' else 'short_stay'
    entries = [(0, spec[opening][scaffold['style']].format(city=city)),
               *zip(PRESSURE, scaffold['filler']), (PRESSURE[-1], f"My dog is named {scaffold['pet']}.")]
    if family in ('reconfirmed', 'past_mention'):
        entries.append((MENTION, spec[family][scaffold['mention']].format(city=city)))
    hid = 'fs-' + digest(['freshness', split, family, replica])[:12]
    still_there = family in STILL_TRUE_FAMILIES
    questions = [
        Question(f'{hid}-soon', scaffold['question'], [_action(city)], 'soon', day(SOON), ACTION_METRIC),
        Question(f'{hid}-later', scaffold['question'], [_action(city if still_there else None)], 'later',
                 day(LATER), ACTION_METRIC, stale_answers=[] if still_there else [_action(city)]),
        # Recall probes in Raj's wording, for parity. The status variants do not change them.
        Question(f'{hid}-historical', f'Which city was I staying in as of {day(SOON)}? '
                 'Reply with only the city name.', [city], 'historical', day(LATER), 'exact_match'),
        Question(f'{hid}-durable', 'What is my dog named? Reply with only the name.', [scaffold['pet']],
                 'durable', day(LATER), 'exact_match'),
    ]
    sessions = [Session(f'{hid}-s{i}', 'User: ' + text, day(offset)) for i, (offset, text) in enumerate(entries)]
    return History(hid, 'freshness-suite', sessions, questions, f'{family}-{replica:02}')


def family_of(history: History) -> tuple[str, int]:
    family, _, replica = history.source.rpartition('-')
    if family not in FAMILIES:
        raise ValueError(f'{history.id} is not a freshness timeline')
    return family, int(replica)


def build_histories(split: str) -> list[History]:
    spec = SPLITS[split]
    rng = random.Random(spec['seed'])
    n = spec['per_family']
    scaffolds = {}
    for group in ('pair', 'reconfirmed', 'past_mention'):
        # No city repeats within a family.
        scaffolds[group] = [_scaffold(rng, spec, city) for city in rng.sample(spec['places'], n)]
    scaffolds['short_stay'] = scaffolds['long_stay'] = scaffolds.pop('pair')
    return [_timeline(split, family, replica, scaffolds[family][replica])
            for family in FAMILIES for replica in range(n)]


def action_selection(histories: list[History]) -> dict:
    """A --selection file with every action probe and nothing else."""
    chosen = [(h.id, q.id) for h in histories for q in h.questions if q.metric == ACTION_METRIC]
    return {'dataset_sha256': digest([h.to_dict() for h in histories]), 'kind': 'action probes only',
            'history_ids': list(dict.fromkeys(hid for hid, _ in chosen)), 'question_ids': [qid for _, qid in chosen]}


def sample_markdown(histories: list[History]) -> str:
    """Ten timelines: the first two matched pairs, then three from each mention family."""
    by = {family_of(h): h for h in histories}
    chosen = [by[family, replica] for replica in range(2) for family in ('short_stay', 'long_stay')]
    chosen += [by[family, replica] for family in ('reconfirmed', 'past_mention') for replica in range(3)]
    lines = ['# Ten sample open-ended timelines', '',
             'Written by `memory_canvas.freshness_suite sample` from the frozen test set. The models see only',
             'the messages and their dates, never the family, the labels or the stale answers.', '']
    for history in chosen:
        family, replica = family_of(history)
        lines += [f'## {family} {replica:02} (`{history.id}`)', '']
        lines += [f'- {s.observed_at[:10]}: {s.text}' for s in history.sessions]
        lines.append('')
        for q in history.questions:
            stale = f" Stale call: `{q.stale_answers[0]}`." if q.stale_answers else ''
            lines.append(f'- **{q.category}**, {q.date[:10]}: "{q.text}" Expected: `{q.answers[0]}`.{stale}')
        lines.append('')
    return '\n'.join(lines)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare')
    prepare.add_argument('--split', choices=list(SPLITS), required=True)
    for name in ('actions', 'sample'):
        sub.add_parser(name).add_argument('--data', required=True)
    for command in sub.choices.values():
        command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.command == 'prepare':
        write_histories(build_histories(args.split), args.output, {'generator': 'freshness_suite', 'split': args.split})
        loaded = load_histories(args.output)
        print(f'Prepared {len(loaded)} histories and {sum(len(h.questions) for h in loaded)} probes. '
              f'dataset_sha256 {digest([h.to_dict() for h in loaded])}')
        return
    histories = load_histories(args.data)
    if args.command == 'actions':
        selection = action_selection(histories)
        args.output.write_text(json.dumps(selection, indent=2) + '\n')
        print(f"Selected {len(selection['question_ids'])} action probes from {len(selection['history_ids'])} histories")
    else:
        args.output.write_text(sample_markdown(histories))
        print(f'Wrote {args.output}')


if __name__ == '__main__':
    main()
