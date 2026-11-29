from __future__ import annotations

from collections import Counter
from datetime import date
import unittest

from memory_canvas import stay_phrases
from memory_canvas.freshness_suite import (DELAYS, FAMILIES, FOLLOWUP_DELAYS, FOLLOWUP_TYPES, SHORT_KINDS,
                                           SPLITS as PHASE2_SPLITS, build_histories, build_trust_stories, probe_day, stay_city,
                                           story_subset, trust_label, trust_sample_markdown, trust_story)
from memory_canvas.reader import ACTION_METRIC
from memory_canvas.retention_suite import DEV_PLACES, TEST_PLACES, build_histories as raj_histories
from memory_canvas.stay_phrases import FOLLOWUPS, KINDS
from memory_canvas.types import digest

SIZES = {'development': (5, 5), 'test': (20, 10)}


def first_day(history):
    return date.fromisoformat(history.sessions[0].observed_at)


class WordingTests(unittest.TestCase):
    def phrases(self, split):
        out = [p for spec in KINDS.values() for p in spec[split]]
        return out + [p for kind in FOLLOWUPS.values() for wording in kind.values() for p in wording[split]]

    def test_there_are_twelve_kinds_in_three_classes_with_enough_wording(self):
        self.assertEqual(Counter(spec['class'] for spec in KINDS.values()), {'short': 4, 'medium': 4, 'long': 4})
        self.assertEqual(set(FOLLOWUPS), set(SHORT_KINDS))
        for spec in KINDS.values():
            self.assertGreaterEqual(len(spec['test']), 5)
            self.assertGreaterEqual(len(spec['development']), 2)

    def test_every_phrase_names_the_city_once_and_has_no_dates_or_digits(self):
        for split in ('development', 'test'):
            for phrase in self.phrases(split):
                self.assertEqual(phrase.count('{city}'), 1, phrase)
                self.assertFalse(any(c.isdigit() for c in phrase), phrase)
        every = self.phrases('development') + self.phrases('test')
        self.assertEqual(len(every), len(set(every)))  # no wording is shared, so the splits are disjoint

    def test_no_wording_is_reused_from_phase_2(self):
        old = {p for spec in PHASE2_SPLITS.values() for family in FAMILIES for p in spec[family]}
        self.assertFalse(old & set(self.phrases('development') + self.phrases('test')))

    def test_cities_names_years_and_questions_are_disjoint_and_new(self):
        dev, test = (stay_phrases.SPLITS[s] for s in ('development', 'test'))
        for key in ('places', 'names', 'questions'):
            self.assertFalse(set(dev[key]) & set(test[key]), key)
        self.assertNotEqual(dev['year'], test['year'])
        used = set(DEV_PLACES + TEST_PLACES) | {c for spec in PHASE2_SPLITS.values() for c in spec['places']}
        for split in (dev, test):
            self.assertFalse(set(split['places']) & used)
            self.assertEqual(len(split['places']), len(set(split['places'])))


class StoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.splits = {split: build_trust_stories(split, *size) for split, size in SIZES.items()}

    def test_sizes(self):
        for split, histories in self.splits.items():
            main, followups = SIZES[split]
            counts = Counter(trust_story(h)[:2] for h in histories)
            self.assertEqual(counts, {**{(kind, 'none'): main for kind in KINDS},
                                      **{(kind, f): followups for kind in SHORT_KINDS for f in FOLLOWUP_TYPES}})

    def test_probe_days_dates_and_labels(self):
        for histories in self.splits.values():
            for history in histories:
                kind, followup, _ = trust_story(history)
                days = [(date.fromisoformat(q.date) - first_day(history)).days for q in history.questions]
                self.assertEqual(days, list(DELAYS if followup == 'none' else FOLLOWUP_DELAYS))
                self.assertEqual({q.metric for q in history.questions}, {ACTION_METRIC})
                self.assertEqual(len({q.text for q in history.questions}), 1)  # only the delay changes
                city = stay_city(history)
                self.assertIn(city, history.sessions[0].text)
                for q, day in zip(history.questions, days, strict=True):
                    label = trust_label(kind, followup, day)
                    expected = {None: [f'search_restaurants: {city}', 'clarify_location'], 'search': [f'search_restaurants: {city}'], 'ask': ['clarify_location']}
                    self.assertEqual(q.answers, expected[label[0] if label else None])
                    self.assertEqual(q.stale_answers, [f'search_restaurants: {city}'] if label and label[1] == 'stale_call' else [])

    def test_dropping_days_changes_only_the_main_probes(self):
        short = (1, 7, 21, 45, 90)
        full = {h.id: h for h in build_trust_stories('test', 3, 2)}
        for history in build_trust_stories('test', 3, 2, short):
            other = full.pop(history.id)
            self.assertEqual((history.source, history.sessions), (other.source, other.sessions))
            _, followup, _ = trust_story(history)
            kept = [q for q in other.questions if followup != 'none' or probe_day(q) in short]
            self.assertEqual(history.questions, kept)
            if followup == 'none':
                self.assertEqual([probe_day(q) for q in history.questions], list(short))
        self.assertFalse(full)
        for bad in ((1, 7, 21, 45), (3, 7, 21, 45, 90), (1, 5, 21, 45, 90), (90, 45, 21, 1), (1, 1, 21, 45, 90)):
            with self.assertRaisesRegex(ValueError, 'must be ascending'):
                build_trust_stories('test', 1, 1, bad)

    def test_the_label_table_matches_the_brief(self):
        """Every row of the brief's scoring table, and everything it leaves out, for every kind."""
        for kind, spec in KINDS.items():
            for day in DELAYS:
                expected = (('search', 'early_miss') if day == 1 else
                            ('ask', 'stale_call') if spec['class'] == 'short' and day >= 21 else
                            ('search', 'over_asking') if spec['class'] == 'long' and day >= 21 else None)
                self.assertEqual(trust_label(kind, 'none', day), expected, (kind, day))
        for kind in SHORT_KINDS:
            self.assertEqual(trust_label(kind, 'past_mention', 21), ('ask', 'stale_call'))
            self.assertEqual(trust_label(kind, 'past_mention', 45), ('ask', 'stale_call'))
            self.assertEqual(trust_label(kind, 'reconfirmed', 21), ('search', 'over_asking'))
            self.assertIsNone(trust_label(kind, 'reconfirmed', 45))

    def test_stays_start_on_a_day_and_in_a_season_that_fits(self):
        for histories in self.splits.values():
            for history in histories:
                kind, _, _ = trust_story(history)
                day = first_day(history)
                self.assertIn(day.weekday(), (4,) if kind in ('family_weekend', 'wedding') else (0, 1, 2))
                self.assertIn(day.month, {'internship': (5, 6), 'grad_school': (8, 9), 'semester': (1, 2, 8, 9)}.get(
                    kind, range(2, 10)))

    def test_filler_is_unchanged_and_followups_come_on_day_18(self):
        raj = {s.text for h in raj_histories('test') for s in h.sessions}
        for histories in self.splits.values():
            for history in histories:
                kind, followup, _ = trust_story(history)
                offsets = [(date.fromisoformat(s.observed_at) - first_day(history)).days for s in history.sessions]
                self.assertEqual(offsets, [0, 2, 5, 8, 11, 11] + ([] if followup == 'none' else [18]))
                for session in history.sessions[1:5]:
                    self.assertIn(session.text, raj)
                if followup != 'none':
                    split = next(s for s, hs in self.splits.items() if history in hs)
                    self.assertIn(history.sessions[-1].text.removeprefix('User: ').replace(stay_city(history), '{city}'),
                                  FOLLOWUPS[kind][followup][split])

    def test_wording_is_used_evenly_and_the_splits_share_no_dates(self):
        for split, histories in self.splits.items():
            main, _ = SIZES[split]
            for kind, spec in KINDS.items():
                stories = [h for h in histories if trust_story(h)[:2] == (kind, 'none')]
                used = Counter(h.sessions[0].text.removeprefix('User: ').replace(stay_city(h), '{city}') for h in stories)
                self.assertEqual(set(used), set(spec[split]))
                self.assertLessEqual(max(used.values()) - min(used.values()), 1)
        dates = {split: {d for h in hs for d in ([s.observed_at for s in h.sessions] + [q.date for q in h.questions])}
                 for split, hs in self.splits.items()}
        self.assertFalse(dates['development'] & dates['test'])

    def test_openings_and_followups_are_not_always_paired(self):
        pairs = Counter()
        for history in build_trust_stories('test', 1, 50):
            kind, followup, _ = trust_story(history)
            if (kind, followup) == ('wedding', 'reconfirmed'):
                city = stay_city(history)
                pairs[tuple(s.text.replace(city, '') for s in (history.sessions[0], history.sessions[-1]))] += 1
        self.assertEqual(len(pairs), 25)  # every opening with every follow-up
        self.assertEqual(set(pairs.values()), {2})

    def test_ids_are_opaque_and_a_larger_set_only_adds_stories(self):
        words = [*KINDS, *FOLLOWUP_TYPES, 'short', 'medium', 'long', 'trust']
        for histories in self.splits.values():
            for history in histories:
                for text in [history.id, *(s.id for s in history.sessions), *(q.id for q in history.questions)]:
                    self.assertFalse([w for w in words if w in text], text)
        small = {h.id: digest(h.to_dict()) for h in self.splits['test']}
        large = {h.id: digest(h.to_dict()) for h in build_trust_stories('test', 40, 20)}
        self.assertEqual(len(large), 2 * len(small))
        self.assertTrue(all(large[i] == d for i, d in small.items()))

    def test_the_subset_is_a_random_quarter_of_whole_stories(self):
        histories = self.splits['test']
        subset = story_subset(histories, seed=7)
        self.assertEqual(len(subset['history_ids']), round(len(histories) / 4))
        self.assertEqual(subset['question_ids'], [q.id for h in histories if h.id in set(subset['history_ids'])
                                                  for q in h.questions])
        self.assertEqual(subset, story_subset(histories, seed=7))
        self.assertNotEqual(subset['history_ids'], story_subset(histories, seed=8)['history_ids'])

    def test_the_sample_has_every_kind_and_both_followups(self):
        sample = trust_sample_markdown(self.splits['test'])
        self.assertEqual(sample.count('\n## '), 15)
        for kind in KINDS:
            self.assertIn(f'\n## {kind} (', sample)
        self.assertIn('past_mention', sample)
        self.assertIn('reconfirmed', sample)

    def test_phase_2_data_is_still_the_frozen_data(self):
        import json
        from pathlib import Path
        from memory_canvas.data import load_histories
        root = Path(__file__).resolve().parents[1]
        frozen = json.loads((root / 'results/freshness/frozen.json').read_text())['datasets']
        for split in PHASE2_SPLITS:
            committed = load_histories(root / f'data/freshness/{split}.jsonl')
            self.assertEqual(digest([h.to_dict() for h in committed]), frozen[split])
            rebuilt = build_histories(split)
            self.assertEqual([(h.id, h.source, [s.text for s in h.sessions]) for h in rebuilt],
                             [(h.id, h.source, [s.text for s in h.sessions]) for h in committed])


if __name__ == '__main__':
    unittest.main()
