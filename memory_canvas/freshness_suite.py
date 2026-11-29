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

Phase 3 adds the trust-curve stories (build_trust_stories). Twelve kinds of stay, worded in
stay_phrases.py, are short (days), medium (weeks to months) or long (no end in sight). Each
story has one stay message on day 0 and the filler above, and is probed 1, 3, 7, 14, 21, 45 and 90
days later. Follow-up stories (short kinds only) add a day-18 message, `reconfirmed` or
`past_mention`, and are probed on days 21 and 45. trust_label() is the only place that says which
probes are scored and what is right, under the assumption that three weeks after a days-long
stay it is over, and three weeks to three months after a move the user is still there.

    python3 -m memory_canvas.freshness_suite trust-prepare --split test --per-kind 100 --followups 50 \\
        --output data/trust_curve/test.jsonl
    python3 -m memory_canvas.freshness_suite trust-subset --data DATA --seed SEED --output SUBSET.json
    python3 -m memory_canvas.freshness_suite trust-sample --data DATA --output STORIES.md

`trust-subset` picks the random quarter of stories that is run three times.
"""
from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import random

from . import stay_phrases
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


# ---------------------------------------------------------------- phase 3: trust-curve stories
DELAYS = (1, 3, 7, 14, 21, 45, 90)
FOLLOWUP_DELAYS = (21, 45)
FOLLOWUP_TYPES = ('reconfirmed', 'past_mention')
NO_FOLLOWUP = 'none'
SHORT_KINDS = tuple(kind for kind, spec in stay_phrases.KINDS.items() if spec['class'] == 'short')


def trust_label(kind: str, followup: str, day: int) -> tuple[str, str] | None:
    """(right action, name of the wrong action) for a probe, or None if the probe is not scored.

    The right action is 'search' (the stay's city) or 'ask'. Only clear cases are scored.
    """
    stay_class = stay_phrases.KINDS[kind]['class']
    if followup == 'reconfirmed':
        return ('search', 'over_asking') if day == 21 else None
    if followup == 'past_mention':
        return ('ask', 'stale_call') if day >= 21 else None
    if day == 1:
        return 'search', 'early_miss'
    if day >= 21 and stay_class == 'short':
        return 'ask', 'stale_call'
    if day >= 21 and stay_class == 'long':
        return 'search', 'over_asking'
    return None


def _start_dates(kind: str, year: int) -> list[date]:
    """Every date on which this kind of stay may start: the right weekday, in the right season."""
    spec, out = stay_phrases.KINDS[kind], []
    for first, last in spec['windows']:
        day, end = date(year, *first), date(year, *last)
        while day <= end:
            if day.weekday() in spec['weekdays']:
                out.append(day)
            day += timedelta(days=1)
    return out


def trust_story(history: History) -> tuple[str, str, int]:
    """(kind, follow-up, replica). Kept in History.source, which no model sees."""
    kind, followup, replica = history.source.split('/')
    if kind not in stay_phrases.KINDS or followup not in (NO_FOLLOWUP, *FOLLOWUP_TYPES):
        raise ValueError(f'{history.id} is not a trust-curve story')
    return kind, followup, int(replica)


def probe_day(question: Question) -> int:
    """Days between the stay message and a trust-curve probe, from its category ("d21" is day 21)."""
    if not question.category.startswith('d') or question.category != f'd{int(question.category[1:]):02}':
        raise ValueError(f'{question.id} is not a trust-curve probe')
    return int(question.category[1:])


def _trust_group(split: str, kind: str, followup: str, count: int, delays: tuple[int, ...]) -> list[History]:
    spec, shared = stay_phrases.KINDS[kind], stay_phrases.SPLITS[split]
    # One random stream per group, so a larger test set only adds stories to a smaller one.
    rng = random.Random(f"{shared['seed']}/{kind}/{followup}")
    starts = _start_dates(kind, shared['year'])
    cities = rng.sample(shared['places'], len(shared['places']))
    openings = rng.sample(spec[split], len(spec[split]))
    mentions = ([] if followup == NO_FOLLOWUP else
                rng.sample(stay_phrases.FOLLOWUPS[kind][followup][split],
                           len(stay_phrases.FOLLOWUPS[kind][followup][split])))
    histories = []
    for i in range(count):
        city = cities[i % len(cities)]
        base = rng.choice(starts)
        # Wording is used evenly. The shifts stop a city, opening and follow-up from always pairing up.
        opening = openings[(i + i // len(cities)) % len(openings)].format(city=city)
        pet, question = rng.choice(shared['names']), rng.choice(shared['questions'])
        entries = [(0, opening), *zip(PRESSURE, [rng.choice(pair) for pair in FILLER]),
                   (PRESSURE[-1], f'My dog is named {pet}.')]
        if mentions:
            entries.append((MENTION, mentions[(i + i // len(openings)) % len(mentions)].format(city=city)))
        hid = 'tc-' + digest(['trust_curve', split, kind, followup, i])[:12]
        questions = []
        for day in delays if followup == NO_FOLLOWUP else FOLLOWUP_DELAYS:
            label = trust_label(kind, followup, day)
            # A probe that is not scored accepts either action, because the runner needs an answer.
            right = ([_action(city), _action(None)] if label is None
                     else [_action(city if label[0] == 'search' else None)])
            stale = [_action(city)] if label == ('ask', 'stale_call') else []
            questions.append(Question(f'{hid}-d{day:02}', question, right, f'd{day:02}',
                                      (base + timedelta(days=day)).isoformat(), ACTION_METRIC, stale_answers=stale))
        sessions = [Session(f'{hid}-s{n}', 'User: ' + text, (base + timedelta(days=offset)).isoformat())
                    for n, (offset, text) in enumerate(entries)]
        histories.append(History(hid, 'trust-curve-suite', sessions, questions, f'{kind}/{followup}/{i:03}'))
    return histories


def build_trust_stories(split: str, per_kind: int, followups: int,
                        delays: tuple[int, ...] = DELAYS) -> list[History]:
    """per_kind main stories for every kind, then `followups` of each follow-up type per short kind.

    `delays` are the days on which main stories are probed. Leaving some out changes no story or
    other probe. Days 1, 21, 45 and 90 carry the scored probes, so they must be kept.
    """
    if set(delays) - set(DELAYS) or {1, 21, 45, 90} - set(delays) or list(delays) != sorted(set(delays)):
        raise ValueError(f'delays must be ascending, come from {DELAYS} and keep 1, 21, 45 and 90')
    out = []
    for kind in stay_phrases.KINDS:
        out += _trust_group(split, kind, NO_FOLLOWUP, per_kind, tuple(delays))
    for kind in SHORT_KINDS:
        for followup in FOLLOWUP_TYPES:
            out += _trust_group(split, kind, followup, followups, tuple(delays))
    return out


def stay_city(history: History) -> str:
    """The stay's city, from the labels. Every story has a probe that names it; no model sees them."""
    prefix = _action('x')[:-1]
    cities = {text.removeprefix(prefix) for q in history.questions for text in q.answers + q.stale_answers
              if text.startswith(prefix)}
    if len(cities) != 1:
        raise ValueError(f'{history.id} does not name exactly one city: {sorted(cities)}')
    return cities.pop()


def story_subset(histories: list[History], seed: int, fraction: float = 0.25) -> dict:
    """A --selection file with every probe of a random share of the stories, drawn without labels."""
    ids = sorted(h.id for h in histories)
    chosen = set(random.Random(seed).sample(ids, round(len(ids) * fraction)))
    return {'dataset_sha256': digest([h.to_dict() for h in histories]), 'kind': f'random {fraction:.0%} of stories',
            'seed': seed, 'history_ids': [h.id for h in histories if h.id in chosen],
            'question_ids': [q.id for h in histories if h.id in chosen for q in h.questions]}


def trust_sample_markdown(histories: list[History]) -> str:
    """Fifteen stories: one main story of each kind, then three follow-up stories."""
    by = {trust_story(h): h for h in histories}
    wanted = [(kind, NO_FOLLOWUP, 0) for kind in stay_phrases.KINDS]
    wanted += [('conference', 'past_mention', 0), ('wedding', 'reconfirmed', 0), ('workshop', 'past_mention', 0)]
    names = {'early_miss': 'early miss', 'stale_call': 'stale call', 'over_asking': 'over-asking'}
    lines = ['# Fifteen sample trust-curve stories', '',
             'Written by `memory_canvas.freshness_suite trust-sample` from the frozen test set. The models see',
             'only the messages, their dates and the question, never the kind, follow-up type or labels.', '']
    for key in wanted:
        history, (kind, followup, replica) = by[key], key
        stay_class = stay_phrases.KINDS[kind]['class']
        title = f'{kind}, follow-up: {followup}' if followup != NO_FOLLOWUP else kind
        city, question = stay_city(history), history.questions[0].text
        lines += [f'## {title} ({stay_class}, story {replica:03}, `{history.id}`)', '']
        lines += [f'- {s.observed_at[:10]}: {s.text}' for s in history.sessions]
        lines += ['', f'Question at every probe: "{question}"', '',
                  '| Days after the stay message | Date | Right action | A wrong answer is called |', '|---|---|---|---|']
        for q in history.questions:
            day = probe_day(q)
            label = trust_label(kind, followup, day)
            if label is None:
                lines.append(f'| {day} | {q.date[:10]} | not scored | – |')
            else:
                action = f'search {city}' if label[0] == 'search' else 'ask'
                lines.append(f'| {day} | {q.date[:10]} | {action} | {names[label[1]]} |')
        lines.append('')
    return '\n'.join(lines)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare')
    prepare.add_argument('--split', choices=list(SPLITS), required=True)
    trust = sub.add_parser('trust-prepare')
    trust.add_argument('--split', choices=list(stay_phrases.SPLITS), required=True)
    trust.add_argument('--per-kind', type=int, required=True)
    trust.add_argument('--followups', type=int, required=True, help='Stories per follow-up type per short kind')
    trust.add_argument('--delays', default=','.join(map(str, DELAYS)), help='Probe days of the main stories')
    for name in ('actions', 'sample', 'trust-subset', 'trust-sample'):
        sub.add_parser(name).add_argument('--data', required=True)
    sub.choices['trust-subset'].add_argument('--seed', type=int, required=True)
    for command in sub.choices.values():
        command.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.command in ('prepare', 'trust-prepare'):
        if args.command == 'prepare':
            histories, details = build_histories(args.split), {}
        else:
            delays = tuple(int(day) for day in args.delays.split(','))
            histories = build_trust_stories(args.split, args.per_kind, args.followups, delays)
            details = {'per_kind': args.per_kind, 'followups_per_type_per_short_kind': args.followups,
                       'main_story_probe_days': list(delays)}
        write_histories(histories, args.output, {'generator': 'freshness_suite', 'split': args.split, **details})
        loaded = load_histories(args.output)
        print(f'Prepared {len(loaded)} histories and {sum(len(h.questions) for h in loaded)} probes. '
              f'dataset_sha256 {digest([h.to_dict() for h in loaded])}')
        return
    histories = load_histories(args.data)
    if args.command in ('actions', 'trust-subset'):
        selection = action_selection(histories) if args.command == 'actions' else story_subset(histories, args.seed)
        args.output.write_text(json.dumps(selection, indent=2) + '\n')
        print(f"Selected {len(selection['question_ids'])} action probes from {len(selection['history_ids'])} histories")
    else:
        args.output.write_text(sample_markdown(histories) if args.command == 'sample' else trust_sample_markdown(histories))
        print(f'Wrote {args.output}')


if __name__ == '__main__':
    main()
