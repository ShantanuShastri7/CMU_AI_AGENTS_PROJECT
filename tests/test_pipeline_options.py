from __future__ import annotations

import json
from pathlib import Path
import unittest

from memory_canvas import extract as extraction
from memory_canvas.config import load_config
from memory_canvas.extract import DATED_STAY_SENTENCE, EXTRACT_PROMPT, EXTRACT_PROMPTS, extract, plan
from memory_canvas.memory import FactCanvas, rank
from memory_canvas.reader import answer
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import Completion, Fact, History, QueryPlan, Question, Session, Usage, timestamp

ROOT = Path(__file__).resolve().parents[1]
QUERY = 'Any good ramen nearby?'  # shares no word with any fact below, so every BM25 score is zero
ASKED = '2033-05-10'


def fact(name, ordinal, *, start=None, end=None, said='2033-04-01', operation='add', value=None, attribute=None):
    return Fact(name, 'user', attribute or f'attribute {name}', value or f'value {name}', f's-{name}', 'q', ordinal,
                '', operation, timestamp(said), timestamp(start), timestamp(end))


def retrieve(facts, *, retrieval='pinned', plan=QueryPlan(), condition='C2', date=ASKED, top_k=8, query=QUERY):
    canvas = FactCanvas(History('h', 'synthetic', [], []), facts, TokenCounter(), 8192, top_k, retrieval=retrieval,
                        storage_bytes=100_000)
    return canvas.retrieve(query, plan, condition, date)


class RankTests(unittest.TestCase):
    def test_default_order_is_unchanged_and_recency_only_breaks_ties(self):
        documents = ['zebra', 'ramen shop', 'apple', 'ramen', 'banana']
        self.assertEqual(rank('nothing here', documents), [0, 1, 2, 3, 4])
        self.assertEqual(rank('nothing here', documents, [1, 5, 1, 2, 3]), [1, 4, 3, 0, 2])
        default, recent = rank('ramen', documents), rank('ramen', documents, [9, 0, 8, 1, 7])
        self.assertEqual(default[:2], recent[:2])  # a better score always beats a newer record
        self.assertEqual((default[2:], recent[2:]), ([0, 2, 4], [0, 2, 4]))


class PinnedRetrievalTests(unittest.TestCase):
    def test_ties_go_to_the_newest_observation_and_then_the_highest_ordinal(self):
        facts = [fact('a', 0, said='2033-04-01'), fact('b', 1, said='2033-04-03'), fact('c', 2, said='2033-04-03'),
                 fact('d', 3, said='2033-04-02')]
        self.assertEqual(retrieve(facts, retrieval='standard').retained_ids, ['a', 'b', 'c', 'd'])
        self.assertEqual(retrieve(facts).retained_ids, ['c', 'b', 'd', 'a'])
        self.assertEqual(retrieve(facts, top_k=2).retained_ids, ['c', 'b'])

    def test_a_key_is_as_recent_as_its_newest_record(self):
        facts = [fact('a', 0, attribute='shared'), fact('b', 1, said='2033-04-05'),
                 fact('c', 2, said='2033-04-09', attribute='shared')]
        view = retrieve(facts)
        self.assertEqual([key[1] for key in view.candidate_keys], ['shared', 'attribute b'])
        self.assertEqual(view.retained_ids[0], 'c')  # within a key, the newest record still comes first

    def test_records_in_force_on_the_question_date_are_pinned_first(self):
        window = dict(start='2033-05-05', end='2033-05-12')
        facts = [fact('trip', 0, **window), *(fact(f'n{i}', i, said='2033-04-20') for i in range(1, 10))]
        self.assertEqual(retrieve(facts).retained_ids[0], 'trip')
        self.assertNotIn('trip', retrieve(facts, retrieval='standard', top_k=3).retained_ids)  # alphabetical
        # valid_from <= question date < valid_to
        for date, pinned in (('2033-05-04', False), ('2033-05-05', True), ('2033-05-11', True), ('2033-05-12', False)):
            ids = retrieve(facts, date=date, top_k=3).retained_ids
            self.assertEqual(ids[:1] == ['trip'], pinned, date)
            self.assertEqual(len(ids), 3)  # pins use up slots
        one_date = [fact('open', 0, start='2033-05-05'), *facts[1:]]
        self.assertNotIn('open', retrieve(one_date, top_k=3).retained_ids)

    def test_at_most_four_records_are_pinned_newest_first_and_the_rest_fill_the_slots(self):
        window = dict(start='2033-05-01', end='2033-06-01')
        trips = [fact(f't{i}', i, said=f'2033-04-0{i + 1}', **window) for i in range(6)]
        others = [fact(f'o{i}', 10 + i, said='2033-05-09') for i in range(4)]
        ids = retrieve(trips + others, top_k=6).retained_ids
        self.assertEqual(ids, ['t5', 't4', 't3', 't2', 'o3', 'o2'])  # the other trips compete like any record

    def test_the_four_record_limit_counts_records_not_keys(self):
        window = dict(start='2033-05-01', end='2033-06-01')
        same_key = [fact(f's{i}', i, said='2033-05-08', attribute='trips', **window) for i in range(4)]
        older = fact('older', 9, said='2033-04-01', **window)
        newer = [fact(f'n{i}', 20 + i, said='2033-05-09') for i in range(3)]
        keys = [key[1] for key in retrieve([*same_key, older, *newer], top_k=4).candidate_keys]
        self.assertEqual(keys, ['trips', 'attribute n2', 'attribute n1', 'attribute n0'])

    def test_records_that_c2_hides_are_never_pinned(self):
        window = dict(start='2033-05-05', end='2033-05-12')
        old = fact('old', 0, operation='set', attribute='city', value='Boston', **window)
        new = fact('new', 1, operation='set', attribute='city', value='Elsewhere', said='2033-05-08',
                   start='2033-05-08', end='2033-05-09')
        newer = [fact(f'n{i}', 10 + i, said='2033-05-09') for i in range(3)]
        # The newer record replaced the old one, and it has ended, so C2 shows neither.
        self.assertEqual([key[1] for key in retrieve([old, new, *newer], top_k=3).candidate_keys],
                         ['attribute n2', 'attribute n1', 'attribute n0'])
        gone = [fact('trip', 0, operation='add', attribute='city', value='Boston', **window),
                fact('gone', 1, operation='retract', attribute='city', value='Boston', said='2033-05-08', **window)]
        self.assertNotIn('city', [key[1] for key in retrieve([*gone, *newer], top_k=3).candidate_keys])

    def test_it_is_for_c2_only_and_the_store_still_decides_first(self):
        facts = [fact('a', 0)]
        for condition in ('C0', 'C1', 'C3'):
            with self.assertRaisesRegex(ValueError, 'only defined for C2'):
                retrieve(facts, condition=condition)
            retrieve(facts, condition=condition, retrieval='standard')
        self.assertEqual(retrieve(facts, condition='C2_pending_active').retained_ids, ['a'])
        with self.assertRaisesRegex(ValueError, 'retrieval must be one of'):
            retrieve(facts, retrieval='newest')


class ExtractionPromptTests(unittest.TestCase):
    sessions = [Session('s0', 'User: I will be in Boston.', timestamp('2033-04-01'))]

    def requests(self, config):
        seen = []

        class Extractor:
            def complete(self, settings, messages, *, role):
                seen.append(messages)
                facts = [dict(entity='user', attribute='city', value='Boston', quote='Boston')]
                # The first reply is invalid, so the recovery request is checked too.
                text = json.dumps({'facts': facts}) if len(seen) > 1 else '{}'
                return Completion({'content': text}, Usage(calls=1), 'stop')

        extract(History('h', 'synthetic', self.sessions, []), config, Extractor())
        return seen

    def test_the_default_prompt_is_unchanged_and_e1_adds_exactly_one_sentence(self):
        default = self.requests({'models': {'reader': {}}})
        explicit = self.requests({'models': {'reader': {}}, 'experiment': {'extraction_prompt': 'default'}})
        dated = self.requests({'models': {'reader': {}}, 'experiment': {'extraction_prompt': 'dated_stay'}})
        self.assertEqual(default, explicit)
        self.assertEqual(len(dated), 2)
        for before, after in zip(default, dated, strict=True):
            self.assertEqual(before[0]['content'], EXTRACT_PROMPT)
            self.assertEqual(after[0]['content'], EXTRACT_PROMPT + '\n' + DATED_STAY_SENTENCE)
            self.assertEqual(before[1:], after[1:])
        self.assertEqual(set(EXTRACT_PROMPTS), {'default', 'dated_stay'})

    def test_every_split_of_a_long_message_gets_the_same_prompt(self):
        sentences = ['Alice owns Atlas. ' + 'a' * 90, 'Bob owns Vega. ' + 'b' * 94]
        history = History('h', 'synthetic', [Session('s', '\n'.join(sentences), timestamp('2033-04-01'))], [])
        prompts = []

        class Extractor:
            def complete(self, settings, messages, *, role):
                prompts.append(messages[0]['content'])
                source = json.loads(messages[1]['content'])['source']
                if '\n' in source:
                    return Completion({'content': '{'}, Usage(calls=1), 'length')
                quote = source.split('.')[0] + '.'
                record = {'entity': 'x', 'attribute': 'owner', 'value': source.split()[0], 'quote': quote}
                return Completion({'content': json.dumps({'facts': [record]})}, Usage(calls=1), 'stop')

        extract(history, {'models': {'reader': {}}, 'experiment': {'extraction_prompt': 'dated_stay'}}, Extractor())
        self.assertEqual(set(prompts), {EXTRACT_PROMPTS['dated_stay']})
        self.assertGreater(len(prompts), 2)

    def test_the_added_sentence_is_general_and_is_the_one_in_the_decision_log(self):
        for word in ('ramen', 'restaurant', 'food', 'city', 'hotel', 'booking', 'search'):
            self.assertNotIn(word, DATED_STAY_SENTENCE.lower())
        self.assertEqual(DATED_STAY_SENTENCE.count('.'), 1)
        log = ' '.join((ROOT / 'results/pipeline_fix/decision_log.md').read_text().replace('>', ' ').split())
        self.assertIn(DATED_STAY_SENTENCE, log)


class PlannerTests(unittest.TestCase):
    question = Question('q', 'Which city was I in as of 2033-05-10?', ['GOLD_ONLY'], date=timestamp('2033-06-01'))

    def ask(self, reply, *, finish='stop', **experiment):
        class Planner:
            def complete(inner, settings, messages, *, role):
                self.assertEqual(role, 'planner')
                self.assertNotIn('GOLD_ONLY', json.dumps(messages))
                return Completion({'content': reply}, Usage(calls=1, input_tokens=10), finish)
        return plan(self.question, {'models': {'reader': {}}, 'experiment': {'planner': 'llm', **experiment}}, Planner())

    def test_a_valid_plan_is_used_and_its_terms_become_the_query(self):
        found, usage = self.ask('{"mode": "current", "as_of": null, "terms": "current city location"}',
                                planner_fallback='rules')
        self.assertEqual((found, usage.calls), (QueryPlan('current', None, 'current city location'), 1))
        seen = []

        class Store:
            def retrieve(self, query, *args):
                seen.append(query)
                raise StopIteration

        with self.assertRaises(StopIteration):
            answer(self.question, found, Store(), 'C2', {'models': {'reader': {}}}, None)
        self.assertEqual(seen, ['current city location'])  # the terms replace the question; nothing is added

    def test_an_invalid_plan_stops_by_default_and_can_fall_back_to_the_rules(self):
        rules = plan(self.question, {}, None)[0]
        self.assertEqual(rules.mode, 'as_of')
        for reply, finish in (('not JSON', 'stop'), ('[]', 'stop'), ('{"mode": "someday"}', 'stop'),
                              ('{"mode": "as_of", "as_of": null}', 'stop'), ('{"mode": "as_of", "as_of": "soon"}', 'stop'),
                              ('{"mode": "current"', 'length')):
            with self.assertRaises(ValueError):
                self.ask(reply, finish=finish)
            found, usage = self.ask(reply, finish=finish, planner_fallback='rules')
            self.assertEqual((found, usage.calls), (rules, 1), reply)  # the planner's call still counts


class UnfinishedTextTests(unittest.TestCase):
    def ask(self, message, finish, **experiment):
        class Reader:
            def complete(self, settings, messages, *, role, nonce):
                return Completion(message, Usage(calls=1), finish)
        store = FactCanvas(History('h', 'synthetic', [], []), [], TokenCounter())
        question = Question('q', 'What is my dog named?', ['Basil'], date=timestamp('2033-06-01'))
        config = {'models': {'reader': {}}, 'experiment': experiment}
        return answer(question, QueryPlan(), store, 'C2', config, Reader())[0]

    def test_only_a_cut_off_reply_without_text_becomes_an_empty_answer(self):
        for finish in ('length', 'max_tokens'):
            with self.assertRaisesRegex(ValueError, 'Missing text response'):
                self.ask({'content': None}, finish)
            self.assertEqual(self.ask({'content': None}, finish, keep_unfinished_text=True), '')
            self.assertEqual(self.ask({'content': 'Bas'}, finish, keep_unfinished_text=True), 'Bas')
            parts = {'content': [{'type': 'text', 'text': 'Basil'}]}
            self.assertEqual(self.ask(parts, finish, keep_unfinished_text=True), 'Basil')
        with self.assertRaisesRegex(ValueError, 'Missing text response'):  # a refusal is still an error
            self.ask({'content': None}, 'stop', keep_unfinished_text=True)
        self.assertEqual(self.ask({'content': ' Basil '}, 'stop', keep_unfinished_text=True), 'Basil')


class ConfigTests(unittest.TestCase):
    def load(self, text):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'x.toml'
            path.write_text(f'[models.reader]\nkind = "mock"\n[experiment]\n{text}\n')
            return load_config(path)

    def test_bad_options_are_refused_and_good_ones_load(self):
        for text in ('retrieval = "newest"', 'extraction_prompt = "e2"', 'planner_fallback = "retry"',
                     'keep_unfinished_text = "yes"'):
            with self.assertRaises(ValueError):
                self.load(text)
        self.load('retrieval = "pinned"\nextraction_prompt = "dated_stay"\nplanner_fallback = "rules"\n'
                  'keep_unfinished_text = true')
        self.assertIs(extraction.EXTRACT_PROMPTS['default'], EXTRACT_PROMPT)


if __name__ == '__main__':
    unittest.main()
