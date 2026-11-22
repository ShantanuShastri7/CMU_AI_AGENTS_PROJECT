import json
from pathlib import Path
import unittest
from dataclasses import asdict, replace

from memory_canvas.data import load_histories
from memory_canvas.extract import extract
from memory_canvas.memory import FactCanvas
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import Fact, History, QueryPlan, timestamp


class RetentionTests(unittest.TestCase):
    def test_pending_trip_survives_pressure_and_stops_applying_at_expiry(self):
        path = Path(__file__).resolve().parents[1] / 'data/fixtures/retention_demo.jsonl'
        history, = load_histories(path)
        facts, _ = extract(history, {'experiment': {'extraction': 'structured'}}, None)
        canvas = FactCanvas(history, facts, TokenCounter(), storage_bytes=450)
        expected = {
            'C2_recency': [False, False, False, False],
            'C2_active': [False, False, False, False],
            'C2_pending_active': [True, False, True, False],
        }
        historical = QueryPlan('as_of', timestamp('2026-12-16'))
        # Query out of order to exercise replay reset. A lookback uses the
        # store at the observation cutoff, even if the requested date is older.
        probes = [('2026-12-16', QueryPlan()), ('2026-12-14', QueryPlan()),
                  ('2026-12-24', historical), ('2026-12-22', QueryPlan())]
        for policy, observations in expected.items():
            for (date, plan), includes_trip in zip(probes, observations):
                with self.subTest(policy=policy, date=date):
                    view = canvas.retrieve('Raj trip city', plan, policy, date)
                    self.assertEqual(facts[0].id in view.retained_ids, includes_trip)
                    self.assertLessEqual(view.stored_bytes, 450)
                    self.assertEqual(view.audit()['evicted_records'], 3)

    def test_eviction_cannot_remove_retraction_while_keeping_old_value(self):
        old = Fact('old', 'Raj', 'city', 'Zürich', 'one', 'I live in Zürich', 0,
                   observed_at=timestamp('2026-12-01'))
        retract = replace(old, id='retract', source_id='two', ordinal=1, operation='retract',
                          observed_at=timestamp('2026-12-03'))
        size = max(len(json.dumps([asdict(f)], ensure_ascii=False).encode()) for f in (old, retract))
        canvas = FactCanvas(History('test', 'synthetic', [], []), [old, retract], TokenCounter(),
                            storage_bytes=size)
        before = canvas.retrieve('Raj city', QueryPlan(), 'C2_recency', '2026-12-02')
        self.assertEqual(before.retained_ids, ['old'])
        self.assertEqual(before.stored_bytes, len(json.dumps([asdict(old)], ensure_ascii=False).encode()))
        after = canvas.retrieve('Raj city', QueryPlan(), 'C2_recency', '2026-12-03')
        self.assertEqual(after.stored_records, 0)
        self.assertEqual(after.evicted_records, 2)
        self.assertEqual(after.stored_bytes, 2)

    def test_active_event_wins_over_newer_distractor(self):
        trip = Fact('trip', 'Raj', 'trip city', 'New York', 'one', 'New York', 0,
                    observed_at=timestamp('2026-12-01'), valid_from=timestamp('2026-12-02'),
                    valid_to=timestamp('2026-12-05'))
        noise = Fact('noise', 'Raj', 'editor', 'VS Code', 'two', 'VS Code', 1,
                     observed_at=timestamp('2026-12-03'))
        cap = len(json.dumps([asdict(trip)], ensure_ascii=False).encode())
        canvas = FactCanvas(History('test', 'synthetic', [], []), [trip, noise], TokenCounter(),
                            storage_bytes=cap)
        for policy, expected in [('C2_recency', ['noise']), ('C2_active', ['trip']),
                                 ('C2_pending_active', ['trip'])]:
            self.assertEqual(canvas.retrieve('Raj trip city', QueryPlan(), policy,
                                             '2026-12-04').retained_ids, expected)
