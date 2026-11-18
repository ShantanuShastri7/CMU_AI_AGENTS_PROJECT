from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import asdict
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from memory_canvas.api import Cache, Client, json_response
from memory_canvas.config import endpoint, load_config, load_env, merge
from memory_canvas.data import load_histories, longmemeval, mab, select, write_histories
from memory_canvas.extract import extract, parse_facts, plan
from memory_canvas.memory import FactCanvas, applicable
from memory_canvas.metrics import lexical, paired_bootstrap, read_results, summarize
from memory_canvas.reader import answer
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter, pack_blocks
from memory_canvas.types import BudgetExceeded, Completion, ContextTooLong, Fact, History, QueryPlan, Question, Session, Usage, timestamp

ROOT = Path(__file__).resolve().parents[1]


def fact(value, ordinal, observed=None, start=None, end=None, operation='set', scope=''):
    return Fact(str(ordinal), 'Atlas', 'owner', value, f's-{ordinal}', value, ordinal,
                scope, operation, timestamp(observed), timestamp(start), timestamp(end))


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.facts = [fact('Alice', 0, '2026-01-01'), fact('Bob', 1, '2026-06-01')]
        self.history = History('h', 'demo', [], [])
        self.store = FactCanvas(self.history, self.facts, TokenCounter(), memory_tokens=3000)

    def values(self, condition='C2', mode='current', target=None, cutoff='2026-12-01'):
        view = self.store.retrieve('Atlas owner', QueryPlan(mode, timestamp(target), 'Atlas owner'), condition, cutoff)
        return [json.loads(x)['value'] for x in view.text.split('\n\n') if x]

    def test_current_and_archive(self):
        self.assertEqual(self.values(), ['Bob'])
        self.assertEqual(self.values(mode='as_of', target='2026-03-01'), ['Alice'])

    def test_future_observation_not_leaked(self):
        for condition in ('C0', 'C1', 'C2', 'C3'):
            self.assertEqual(self.values(condition, cutoff='2026-03-01'), ['Alice'])

    def test_backdated_observation_cutoff(self):
        self.facts.append(fact('Carol', 2, '2027-01-01', '2026-02-01'))
        self.store = FactCanvas(self.history, self.facts, TokenCounter())
        self.assertEqual(self.values(mode='as_of', target='2026-03-01'), ['Alice'])

    def test_current_overwrite_matches_canvas(self):
        self.assertEqual(self.values('C1'), self.values('C2'))
        self.assertEqual(self.values('C1', 'as_of', '2026-03-01'), ['Bob'])

    def test_candidates_canvas_conditions_identical(self):
        args = ('Atlas owner', QueryPlan(), 'C2', '2026-12-01')
        a = self.store.retrieve(*args)
        b = self.store.retrieve(args[0], args[1], 'C3', args[3])
        self.assertEqual(a.candidate_keys, b.candidate_keys)
        self.assertEqual(a.stored_bytes, b.stored_bytes)
        self.assertGreater(len(b.retained_ids), len(a.retained_ids))

    def test_c0_keeps_superseded(self):
        self.assertEqual(set(self.values('C0')), {'Alice', 'Bob'})

    def test_add_preserves_multiple_values(self):
        chain = [fact('Paris', 0, operation='add'), fact('Madrid', 1, operation='add')]
        self.assertEqual(len(applicable(chain, None)), 2)

    def test_retract_no_old_value_revival(self):
        chain = self.facts + [fact('Bob', 2, '2026-07-01', operation='retract')]
        self.assertEqual(applicable(chain, timestamp('2026-12-01')), [])
        self.assertEqual(applicable(chain, timestamp('2026-03-01'))[0].value, 'Alice')

    def test_expiry_no_old_value_revival(self):
        chain = [self.facts[0], fact('Bob', 1, '2026-06-01', end='2026-07-01')]
        self.assertEqual(applicable(chain, timestamp('2026-12-01')), [])

    def test_effective_order_beats_observation_order(self):
        chain = self.facts + [fact('Carol', 2, '2026-08-01', start='2026-02-01')]
        self.assertEqual(applicable(chain, timestamp('2026-12-01'))[0].value, 'Bob')

    def test_scope_is_separate(self):
        f = fact('Carol', 2, '2026-08-01', scope='backup')
        store = FactCanvas(self.history, self.facts + [f], TokenCounter())
        v = store.retrieve('Atlas owner', QueryPlan(), 'C2', '2026-12-01')
        self.assertEqual(len(v.retained_ids), 2)

    def test_memory_budget_no_chopped_records(self):
        store = FactCanvas(self.history, self.facts, TokenCounter(), memory_tokens=32)
        view = store.retrieve('Atlas', QueryPlan(), 'C3', None)
        self.assertLessEqual(view.memory_tokens, 32)
        self.assertGreater(view.dropped_records, 0)
        for block in view.text.split('\n\n'):
            if block:
                json.loads(block)

    def test_raw_baselines_cutoff_and_full_history(self):
        h = History('raw', 'demo', [Session('old', 'old text', '2026-01-01T00:00:00+00:00'),
            Session('future', 'hidden future', '2027-01-01T00:00:00+00:00')], [])
        store = FactCanvas(h, [], TokenCounter())
        for mode in ('raw_rag', 'recent', 'full_history'):
            view = store.retrieve('text', QueryPlan(), mode, '2026-12-01')
            self.assertNotIn('hidden future', view.text)
            self.assertIn('old text', view.text)
        self.assertFalse(store.retrieve('text', QueryPlan(), 'full_history', None).budgeted)


class DataTests(unittest.TestCase):
    def test_native_dates(self):
        self.assertEqual(timestamp('2023/05/20 (Sat) 02:25'), '2023-05-20T02:25:00+00:00')
        with self.assertRaises(ValueError):
            timestamp('last Tuesday')

    def test_lme_gold_not_in_source(self):
        rows = [dict(question_id='q_abs', question='Q', answer='GOLD_LABEL', question_type='knowledge-update',
            question_date='2026/12/01 (Tue) 00:00', haystack_session_ids=['s'], haystack_dates=['2026/01/01 (Thu) 00:00'],
            haystack_sessions=[[{'role': 'user', 'content': 'Owner Alice', 'has_answer': True, 'gold': 'SECRET'}]], answer_session_ids=['s'])]
        h = longmemeval(rows)[0]
        self.assertEqual(h.sessions[0].text, 'user: Owner Alice')
        self.assertTrue(h.questions[0].abstention)
        self.assertNotIn('has_answer', h.sessions[0].text)

    def test_mab_only_context_and_all_questions(self):
        row = dict(context='Known context.', questions=['one?', 'two?'], answers=[['a'], ['b']],
                   metadata={'source': 'fact_sh_32k', 'qa_pair_ids': ['a', 'b'], 'previous_events': ['GOLD_SECRET']})
        h = mab([row], 'fact_sh')[0]
        self.assertEqual(h.sessions[0].text, 'Known context.')
        self.assertEqual(len(h.questions), 2)
        self.assertEqual(h.questions[0].answers, ['a'])
        with self.assertRaises(ValueError):
            mab([row], 'nonexistent')

    def test_selection_preserves_whole_history(self):
        histories = load_histories(ROOT / 'data/fixtures/demo.jsonl')
        selected = select(histories, limit=1)
        original = next(h for h in histories if h.id == selected[0].id)
        self.assertEqual(selected[0].sessions, original.sessions)
        self.assertEqual(sum(len(h.questions) for h in selected), 1)

    def test_fact_provenance_validation(self):
        with self.assertRaises(ValueError):
            parse_facts({'facts':[{'entity':'x', 'attribute':'y', 'value':'z', 'quote':'invented'}]}, 'source', 's', None, 0)

    def test_reject_invalid_validity(self):
        with self.assertRaises(ValueError):
            parse_facts({'facts':[dict(entity='x', attribute='y', value='z', quote='z', valid_from='2026-02-01', valid_to='2026-01-01')]}, 'z', 's', None, 0)

    def test_rule_planner_uses_question_only(self):
        q = Question('q', 'Who owned Atlas as of 2026-03-01?', ['DO_NOT_USE'])
        p, u = plan(q, {}, None)
        self.assertEqual(p.mode, 'as_of')
        self.assertNotIn('DO_NOT_USE', str(p))
        self.assertEqual(u.calls, 0)

    def test_metrics_mab_semantics(self):
        self.assertEqual(lexical('It is THE blue-car.', ['bluecar'])['substring_exact_match'], 1)
        self.assertEqual(lexical('answer Bob', ['Alice', 'Bob'])['substring_exact_match'], 1)
        self.assertEqual(lexical('yesterday', ['yes'])['f1'], 0)


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Cache(Path(self.tmp.name) / 'cache.sqlite')
        self.addCleanup(self.cache.db.close)
        self.settings = {'base_url': 'https://example.invalid/v1', 'model': 'test', 'max_tokens': 8}

    def transport(self, *args):
        return {'choices':[{'message':{'role':'assistant','content':'Bob'},'finish_reason':'stop'}],
                'usage':{'prompt_tokens':100,'completion_tokens':2}}

    def test_cache_counts_logical_and_physical_separately(self):
        client = Client(self.cache, TokenCounter(), transport=self.transport)
        messages = [{'role': 'user', 'content':'question'}]
        a = client.complete(self.settings, messages, role='reader')
        b = client.complete(self.settings, messages, role='reader')
        self.assertFalse(a.cache_hit)
        self.assertTrue(b.cache_hit)
        self.assertEqual(client.logical_usage.input_tokens, 200)
        self.assertEqual(client.physical_usage.input_tokens, 100)
        self.assertEqual(client.attempts, 1)

    def test_cache_namespace_and_replicate_separate(self):
        client = Client(self.cache, TokenCounter(), transport=self.transport)
        for nonce in (0, 1):
            client.complete(self.settings, [], role='reader', nonce=nonce)
        client.complete({**self.settings, 'cache_namespace':'new'}, [], role='reader')
        self.assertEqual(client.attempts, 3)

    def test_no_auth_in_cache(self):
        with patch.dict(os.environ, {'TEST_CANVAS_KEY':'SECRET_CREDENTIAL'}):
            client = Client(self.cache, TokenCounter(), transport=self.transport)
            client.complete({**self.settings, 'api_key_env':'TEST_CANVAS_KEY'}, [], role='reader')
        records = self.cache.db.execute('SELECT key,value FROM cache').fetchall()
        self.assertNotIn('SECRET_CREDENTIAL', str(records))

    def test_budget_blocks_before_transport(self):
        client = Client(self.cache, TokenCounter(), {'max_api_attempts':0}, self.transport)
        with self.assertRaises(BudgetExceeded):
            client.complete(self.settings, [], role='reader')
        self.assertEqual(client.attempts, 0)

    def test_context_fails_without_truncation(self):
        client = Client(self.cache, TokenCounter(), transport=self.transport)
        with self.assertRaises(ContextTooLong):
            client.complete({**self.settings, 'context_window':10}, [{'role':'user','content':'large'*100}], role='reader')

    def test_truncated_json_rejected(self):
        with self.assertRaises(ValueError):
            json_response(Completion({'content':'{"facts":[]}'}, Usage(), 'length'))

    def test_dotenv_no_execution_or_override(self):
        path = Path(self.tmp.name) / '.env'
        path.write_text('TEST_CANVAS_VALUE="$(do-not-execute)"\nTEST_CANVAS_EXISTING=new\n')
        with patch.dict(os.environ, {'TEST_CANVAS_EXISTING':'old'}, clear=True):
            load_env(path)
            self.assertEqual(os.environ['TEST_CANVAS_VALUE'], '$(do-not-execute)')
            self.assertEqual(os.environ['TEST_CANVAS_EXISTING'], 'old')

    def test_credentials_in_url_rejected(self):
        with self.assertRaises(ValueError):
            endpoint({'base_url':'https://user:secret@example.com/v1', 'model':'m'})

    def test_full_completion_url_normalizes(self):
        url, _, _ = endpoint({'base_url':'https://example.com/v1/chat/completions/', 'model':'m'})
        self.assertEqual(url, 'https://example.com/v1')


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.config = load_config(ROOT / 'configs/demo.toml')
        self.data = ROOT / 'data/fixtures/demo.jsonl'

    def run_demo(self, config=None, subdir='run', **kwargs):
        with redirect_stdout(io.StringIO()):
            return run(config or self.config, self.data, self.path / subdir, self.path / 'cache.sqlite', **kwargs)

    def test_end_to_end_resume_and_logical_cost(self):
        summary = self.run_demo()
        self.assertTrue(summary['all_planned_successful'])
        self.assertEqual(summary['successful_records'], 28)
        summary2 = self.run_demo()
        self.assertEqual(summary2['successful_records'], 28)
        ledger = read_results(self.path / 'run/invocations.jsonl')
        self.assertEqual(ledger[-1]['physical_api_attempts'], 0)
        rows = read_results(self.path / 'run/results.jsonl')
        self.assertTrue(all(r['reader_usage']['calls'] == 1 for r in rows))
        current = next(r for r in rows if r['question_id'] == 'demo-current' and r['condition'] == 'C2')
        self.assertEqual(current['prediction'], 'Bob')
        self.assertEqual(current['score'], 1)

    def test_tool_mode_end_to_end(self):
        config = load_config(ROOT / 'configs/demo_tools.toml')
        summary = self.run_demo(config)
        self.assertTrue(summary['all_planned_successful'])
        for row in read_results(self.path / 'run/results.jsonl'):
            self.assertEqual(row['tool_calls'], 1)
            self.assertEqual(row['reader_usage']['calls'], 2)

    def test_config_change_cannot_resume(self):
        self.run_demo()
        with self.assertRaises(ValueError):
            self.run_demo(merge(self.config, {'experiment':{'memory_tokens':1024}}))

    def test_budget_incomplete_not_fake_zero_score(self):
        config = merge(self.config, {'budget':{'max_api_attempts':1}})
        summary = self.run_demo(config)
        self.assertFalse(summary['all_planned_successful'])
        self.assertLess(summary['successful_records'], summary['planned_records'])

    def test_paired_clusters_are_histories(self):
        self.run_demo()
        result = paired_bootstrap(self.path / 'run', repetitions=100)
        self.assertEqual(result['histories'], 3)
        self.assertEqual(result['paired_questions'], 7)

    def test_gold_mutation_cannot_change_predictions_or_extraction(self):
        histories = load_histories(self.data)
        cache = Cache(self.path / 'second.sqlite')
        self.addCleanup(cache.db.close)
        client = Client(cache, TokenCounter())
        before, _ = extract(histories[0], self.config, client)
        histories[0].questions[0].answers = ['GOLD_NEVER_PROMPTED']
        after, _ = extract(histories[0], self.config, client)
        self.assertEqual(before, after)
        q = histories[0].questions[0]
        p, _ = plan(q, self.config, client)
        store = FactCanvas(histories[0], after, TokenCounter())
        result = answer(q, p, store, 'C2', self.config, client)
        self.assertEqual(result[0], 'Bob')

    def test_real_llm_path_with_fake_transport_no_gold_in_prompts(self):
        h = History('plain', 'memoryagentbench', [Session('s', 'Atlas owner is Alice.', timestamp('2026-01-01'))],
                    [Question('q', 'Who owns Atlas?', ['SECRET_GOLD'], date=timestamp('2026-12-01'))])
        path = self.path / 'plain.jsonl'
        write_histories([h], path, {})
        config = merge(self.config, {'experiment':{'extraction':'llm','conditions':['C0','C1','C2','C3']},
            'models':{'reader':{'kind':'openai','base_url':'https://example.invalid/v1', 'model':'fake',
                               'base_url_env':'UNUSED_BASE', 'model_env':'UNUSED_MODEL', 'api_key_env':''}}})
        captured = []
        def transport(url, headers, payload, timeout):
            captured.append(payload)
            if payload['messages'][0]['content'].startswith('Extract grounded'):
                text = json.dumps({'facts':[dict(entity='Atlas', attribute='owner', value='Alice', quote='Atlas owner is Alice.')]})
            else:
                text = 'Alice'
            return {'choices':[{'message':{'role':'assistant','content':text},'finish_reason':'stop'}],
                    'usage':{'prompt_tokens':100,'completion_tokens':20}}
        cache = Cache(self.path / 'llm.sqlite')
        self.addCleanup(cache.db.close)
        client = Client(cache, TokenCounter(), transport=transport)
        with redirect_stdout(io.StringIO()):
            result = run(config, path, self.path / 'llm', client=client)
        self.assertTrue(result['all_planned_successful'])
        self.assertNotIn('SECRET_GOLD', json.dumps(captured))
        rows = read_results(self.path / 'llm/results.jsonl')
        self.assertTrue(all(r['amortized_ingest_usage']['input_tokens'] == 100 for r in rows))
        self.assertTrue(all(r['amortized_system_usage']['input_tokens'] == 200 for r in rows))
        self.assertLess(client.attempts, sum(r['reader_usage']['calls'] for r in rows) + 1)

    def test_official_judge_function_loading_no_optional_imports(self):
        from memory_canvas.judge import load_upstream_prompt
        path = self.path / 'upstream.py'
        path.write_text('import nonexistent_optional_dependency\ndef get_anscheck_prompt(task, question, answer, response, abstention=False):\n    return question + answer + response\n')
        fn = load_upstream_prompt(path)
        self.assertEqual(fn('x', 'Q', 'A', 'P'), 'QAP')


if __name__ == '__main__':
    unittest.main()
