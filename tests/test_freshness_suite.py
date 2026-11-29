from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date
import unittest

from memory_canvas.freshness_suite import (FAMILIES, LATER, MENTION, SOON, SPLITS, STALE_FAMILIES,
                                           action_selection, build_histories, family_of, sample_markdown)
from memory_canvas.reader import ACTION_METRIC
from memory_canvas.retention_suite import DEV_PLACES, TEST_PLACES, build_histories as raj_histories
from memory_canvas.types import digest


def days(history):
    first = date.fromisoformat(history.sessions[0].observed_at)
    return {q.category: (date.fromisoformat(q.date) - first).days for q in history.questions}


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.splits = {split: build_histories(split) for split in SPLITS}

    def test_sizes_dates_and_labels(self):
        for split, histories in self.splits.items():
            per_family = SPLITS[split]['per_family']
            self.assertEqual(Counter(family_of(h)[0] for h in histories), dict.fromkeys(FAMILIES, per_family))
            for history in histories:
                family, _ = family_of(history)
                questions = {q.category: q for q in history.questions}
                self.assertEqual(list(questions), ['soon', 'later', 'historical', 'durable'])
                self.assertEqual(days(history), {'soon': SOON, 'later': LATER, 'historical': LATER, 'durable': LATER})
                search = questions['soon'].answers
                self.assertTrue(search[0].startswith('search_restaurants: '))
                stale = family in STALE_FAMILIES
                self.assertEqual(questions['later'].answers, ['clarify_location'] if stale else search)
                self.assertEqual(questions['later'].stale_answers, search if stale else [])
                self.assertEqual(questions['soon'].stale_answers, [])
                self.assertEqual({q.metric for q in history.questions}, {ACTION_METRIC, 'exact_match'})

    def test_this_week_still_covers_the_next_day(self):
        for histories in self.splits.values():
            for history in histories:
                self.assertIn(date.fromisoformat(history.sessions[0].observed_at).strftime('%a'), ('Mon', 'Tue', 'Wed'))

    def test_a_matched_pair_differs_only_in_its_opening_message(self):
        for histories in self.splits.values():
            by = {family_of(h): h for h in histories}
            for replica in range(len(histories) // len(FAMILIES)):
                short, long = by['short_stay', replica], by['long_stay', replica]
                for left, right in zip(short.sessions[1:], long.sessions[1:], strict=True):
                    self.assertEqual((left.text, left.observed_at), (right.text, right.observed_at))
                self.assertNotEqual(short.sessions[0].text, long.sessions[0].text)
                self.assertEqual(short.sessions[0].observed_at, long.sessions[0].observed_at)
                for left, right in zip(short.questions, long.questions, strict=True):
                    self.assertEqual((left.text, left.date), (right.text, right.date))

    def test_only_the_two_mention_families_get_a_day_18_message(self):
        for histories in self.splits.values():
            for history in histories:
                family, _ = family_of(history)
                first = date.fromisoformat(history.sessions[0].observed_at)
                offsets = [(date.fromisoformat(s.observed_at) - first).days for s in history.sessions]
                self.assertEqual(offsets, [0, 2, 5, 8, 11, 11] + [MENTION] * (family in ('reconfirmed', 'past_mention')))
                city = history.questions[0].answers[0].partition(': ')[2]
                self.assertIn(city, history.sessions[0].text)
                if offsets[-1] == MENTION:
                    self.assertIn(city, history.sessions[-1].text)

    def test_filler_is_the_filler_of_the_retention_suite(self):
        raj = {s.text for h in raj_histories('test') + raj_histories('development') for s in h.sessions}
        for histories in self.splits.values():
            for history in histories:
                for session in history.sessions[1:5]:
                    self.assertIn(session.text, raj)

    def test_splits_share_no_cities_names_dates_or_phrasings(self):
        dev, test = (SPLITS[s] for s in ('development', 'test'))
        for key in ('places', 'names', 'questions', *FAMILIES):
            self.assertFalse(set(dev[key]) & set(test[key]), key)
        self.assertFalse((set(dev['places']) | set(test['places'])) & set(DEV_PLACES + TEST_PLACES))
        dates = {split: {s.observed_at for h in hs for s in h.sessions} for split, hs in self.splits.items()}
        self.assertLess(max(dates['development']), min(dates['test']))
        for histories in self.splits.values():
            cities = defaultdict(list)
            for history in histories:
                cities[family_of(history)[0]].append(history.questions[0].answers[0])
            for family, seen in cities.items():
                self.assertEqual(len(seen), len(set(seen)), family)

    def test_action_selection_and_sample_cover_what_they_claim(self):
        histories = self.splits['test']
        selection = action_selection(histories)
        self.assertEqual(len(selection['question_ids']), 80)
        self.assertTrue(all(q.endswith(('-soon', '-later')) for q in selection['question_ids']))
        sample = sample_markdown(histories)
        self.assertEqual(sample.count('\n## '), 10)
        self.assertEqual({f: sample.count(f'## {f} ') for f in FAMILIES},
                         {'short_stay': 2, 'long_stay': 2, 'reconfirmed': 3, 'past_mention': 3})

    def test_ids_do_not_name_the_family_and_the_data_is_deterministic(self):
        for split, histories in self.splits.items():
            for history in histories:
                for text in [history.id, history.benchmark, *(s.id for s in history.sessions),
                             *(q.id for q in history.questions)]:
                    self.assertFalse([f for f in FAMILIES if f in text], text)
            again = build_histories(split)
            self.assertEqual(digest([h.to_dict() for h in histories]), digest([h.to_dict() for h in again]))


if __name__ == '__main__':
    unittest.main()
