import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from memory_canvas.error_attribution import (examples, has_memory, names, run_rows, span, summarize_errors)
from memory_canvas.memory import FactCanvas
from memory_canvas.reader import ACTION_METRIC
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import Fact, History, QueryPlan, Question, Session, digest, timestamp


def fact(name, attribute, value, source='s0', *, entity='user', scope='', start=None, end=None,
         operation='add', said='2027-04-01', ordinal=0):
    return Fact(name, entity, attribute, value, source, 'quote', ordinal, scope, operation,
                timestamp(said), timestamp(start), timestamp(end))


class RuleTests(unittest.TestCase):
    def test_a_city_counts_only_in_fields_the_reader_sees(self):
        self.assertTrue(names(fact('a', 'departure_date', '2027-05-09', scope='trip_to_salt_lake_city'), 'Salt Lake City'))
        hidden = fact('b', 'destination', 'elsewhere')
        hidden.quote = 'My trip is to Boston.'
        self.assertFalse(names(hidden, 'Boston'))
        self.assertFalse(names(fact('c', 'destination', 'Bostonia'), 'Boston'))

    def test_dates_are_read_from_fields_or_from_the_value(self):
        self.assertEqual(span(fact('a', 'stay', 'Boston', start='2027-05-01', end='2027-05-08')),
                         ('2027-05-01', '2027-05-08'))
        self.assertEqual(span(fact('b', 'check_in_date', '2027-05-01')), ('2027-05-01', None))
        self.assertEqual(span(fact('c', 'trip_departure_date', '2027-05-08')), (None, '2027-05-08'))
        self.assertEqual(span(fact('d', 'stay period', '2027-05-01 to 2027-05-08')), ('2027-05-01', '2027-05-08'))
        self.assertEqual(span(fact('e', 'destination', 'Boston')), (None, None))

    def test_split_records_count_only_in_the_combined_reading(self):
        split = [fact('a', 'destination', 'Boston'), fact('b', 'check_in_date', '2027-05-01'),
                 fact('c', 'check_out_date', '2027-05-08')]
        self.assertFalse(has_memory(split, 'stay', 'Boston', '2027-05-03', 'single', None))
        self.assertTrue(has_memory(split, 'stay', 'Boston', '2027-05-03', 'combined', None))
        self.assertFalse(has_memory(split, 'stay', 'Boston', '2027-05-08', 'combined', None))  # ends are exclusive
        self.assertTrue(has_memory(split, 'ended', 'Boston', '2027-05-08', 'combined', None))
        other_message = [split[0], fact('d', 'check_out_date', '2027-05-08', source='s1')]
        self.assertFalse(has_memory(other_message, 'ended', 'Boston', '2027-05-09', 'combined', None))

    def test_a_change_must_be_stated_not_just_come_from_that_message(self):
        plain = fact('a', 'trip_destination', 'Denver', 's6', scope='trip to Denver')
        said = fact('b', 'trip_status', 'cut short', 's6', scope='trip to Denver')
        self.assertFalse(has_memory([plain], 'changed', 'Denver', '2027-05-10', 'single', 's6'))
        self.assertTrue(has_memory([plain, said], 'changed', 'Denver', '2027-05-10', 'single', 's6'))
        self.assertFalse(has_memory([said], 'changed', 'Denver', '2027-05-10', 'single', 's0'))
        retracted = fact('c', 'trip_status', 'cut short', 's6', operation='retract')
        self.assertFalse(has_memory([retracted], 'changed', 'Denver', '2027-05-10', 'single', 's6'))


class PipelineTests(unittest.TestCase):
    """One probe per step, with retrieval small enough to lose records on purpose."""

    def run_case(self, facts, gold, predicted, phase, day, *, scenario='short_trip', stale=(), condition='C2',
                 storage_bytes=None, top_k=2, sessions=None, tamper=False):
        sessions = sessions or [Session('h-s0', 'User: I will be in Boston.', timestamp('2027-04-01'))]
        question = Question('q', 'Any good ramen nearby?', [gold], phase, timestamp(day), ACTION_METRIC,
                            stale_answers=list(stale))
        history = History('h', 'retention-suite', sessions, [question], scenario)
        exp = {'memory_tokens': 2048, 'top_k': top_k, 'raw_chunk_chars': 4000}
        if storage_bytes:
            exp['storage_bytes'] = storage_bytes
        canvas = FactCanvas(history, facts, TokenCounter(), 2048, top_k, 4000, storage_bytes=storage_bytes)
        view = canvas.retrieve(question.text, QueryPlan('current', None, question.text), condition, question.date)
        ids = ['tampered'] if tamper else view.retained_ids
        row = {'question_id': 'q', 'condition': condition, 'replicate': 0, 'status': 'ok', 'prediction': predicted,
               'score': float(predicted == gold), 'memory': [{'retained_ids': ids}],
               'stale_action': (predicted in stale) if stale else None}
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = Path(tmp)
            (run_dir / 'stores').mkdir()
            (run_dir / 'stores' / f'{digest("h")[:24]}.json').write_text(json.dumps({'facts': [asdict(f) for f in facts]}))
            (run_dir / 'results.jsonl').write_text(json.dumps(row) + '\n')
            (run_dir / 'manifest.json').write_text(json.dumps(
                {'dataset_sha256': digest([history.to_dict()]), 'config': {'experiment': exp}}))
            return run_rows([history], condition, run_dir)

    STAY = dict(gold='search_restaurants: Boston', predicted='clarify_location', phase='during', day='2027-05-03')

    def step(self, facts, **options):
        (error,), _ = self.run_case(facts, **{**self.STAY, **options})
        return error['step'], error['step_combined']

    def test_each_step_of_the_pipeline(self):
        dated = fact('trip', 'trip_city', 'Boston', 'h-s0', start='2027-05-01', end='2027-05-08')
        noise = [fact(f'n{i}', f'favorite_{i}', 'tea', 'h-s1', ordinal=i + 1, said='2027-04-02') for i in range(3)]
        split = [fact('a', 'trip_city', 'Boston', 'h-s0'), fact('b', 'trip_start', '2027-05-01', 'h-s0', ordinal=1),
                 fact('c', 'trip_end', '2027-05-08', 'h-s0', ordinal=2)]
        self.assertEqual(self.step(noise), ('extraction', 'extraction'))
        # No question word matches, so ties are broken alphabetically and "favorite_*" fills the top 2.
        self.assertEqual(self.step([dated, *noise]), ('ranking', 'ranking'))
        self.assertEqual(self.step([*split, *noise]), ('extraction', 'ranking'))
        self.assertEqual(self.step([dated], top_k=2), ('reader', 'reader'))
        size = len(json.dumps(asdict(noise[0]), ensure_ascii=False).encode()) + 2
        self.assertEqual(self.step([*split, *noise], condition='C2_recency', storage_bytes=3 * size, top_k=9),
                         ('extraction', 'evicted'))

    def test_an_expired_record_hidden_by_the_date_check_is_not_a_reader_error(self):
        dated = fact('stay', 'stay', 'Boston', 'h-s0', start='2027-05-01', end='2027-05-08')
        undated = fact('dest', 'destination', 'Boston', 'h-s0', ordinal=1)
        (error,), _ = self.run_case([dated, undated], 'clarify_location', 'search_restaurants: Boston', 'after',
                                    '2027-05-09', stale=['search_restaurants: Boston'])
        self.assertEqual((error['needed'], error['step'], error['cause']), ('ended', 'date_check', 'retrieval'))
        self.assertEqual(error['old_city_end_date'], 'none')
        self.assertIn('destination | Boston', error['old_city_records_shown'])

    def test_correct_probes_are_not_errors_and_context_is_counted(self):
        dated = fact('trip', 'trip_city', 'Boston', 'h-s0', start='2027-05-01', end='2027-05-08')
        errors, context = self.run_case([dated], **{**self.STAY, 'predicted': 'search_restaurants: Boston'})
        self.assertEqual(errors, [])
        self.assertEqual(context['during_probes_with_a_city_answer']['city shown'], {'right': 1, 'probes': 1})
        self.assertEqual(context['probes_whose_question_matches_no_stored_memory'], 1)

    def test_unreproducible_retrieval_stops_the_analysis(self):
        with self.assertRaisesRegex(ValueError, 'rebuilt retrieval differs'):
            self.run_case([fact('trip', 'trip_city', 'Boston')], **self.STAY, tamper=True)

    def test_a_probe_that_is_both_kinds_of_error_counts_once(self):
        base = {'step': 'reader', 'step_combined': 'reader', 'cause': 'reader', 'cause_combined': 'reader',
                'city_shown': True, 'old_city_end_date': 'none', 'scenario': 'cancelled', 'condition': 'C2'}
        rows = [{**base, 'question_id': 'a', 'wrong_during': True, 'stale_call': True},
                {**base, 'question_id': 'b', 'wrong_during': True, 'stale_call': False,
                 'step': 'ranking', 'cause': 'retrieval'}]
        summary = summarize_errors(rows)
        self.assertEqual((summary['errors'], summary['both'], summary['stale_calls']), (2, 1, 1))
        self.assertEqual(summary['single']['reader_share'], 0.5)
        self.assertEqual(summary['combined']['reader_share'], 1.0)
        self.assertEqual([r['question_id'] for r in examples(rows)], ['b', 'a'])


if __name__ == '__main__':
    unittest.main()
