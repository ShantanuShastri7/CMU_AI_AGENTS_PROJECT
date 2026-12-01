from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from urllib.error import URLError

from memory_canvas.api import Cache, Client
from memory_canvas.data import write_histories
from memory_canvas.extract import extract, parse_facts
from memory_canvas.memory import FactCanvas
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import BudgetExceeded, History, QueryPlan, Question, Session
from scripts.monitor_run import extraction_keys, snapshot


def reply(quote='invented', finish='stop'):
    content = {'facts': [{'entity': 'Atlas', 'attribute': 'owner', 'value': 'Alice', 'quote': quote}]}
    return {'choices': [{'message': {'role': 'assistant', 'content': json.dumps(content)}, 'finish_reason': finish}],
            'usage': {'prompt_tokens': 100, 'completion_tokens': 20}}


class SourceExcerptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cache = Cache(self.root/'cache.sqlite')
        self.addCleanup(self.cache.db.close)
        self.config = {'models': {'reader': {'base_url': 'https://example.invalid/v1', 'model': 'fake', 'retries': 0}},
                       'experiment': {'extraction': 'llm', 'extraction_repairs': 1,
                                      'extraction_min_chunk_chars': 100, 'extraction_failure_policy': 'source_excerpt'}}
        self.history = History('h', 'demo', [Session('s', 'Atlas is Alice.', '2026-01-01T00:00:00+00:00')], [])

    def test_failed_leaf_preserves_source_with_audited_type_and_cost(self):
        client = Client(self.cache, TokenCounter(), transport=lambda *args: reply())
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual(client.attempts, 2)
        self.assertEqual(usage.input_tokens, 200)
        self.assertEqual(len(facts), 1)
        fact = facts[0]
        self.assertEqual(fact.record_type, 'source_excerpt')
        self.assertEqual(fact.value, self.history.sessions[0].text)
        self.assertEqual(fact.quote, fact.value)
        self.assertEqual(fact.operation, 'add')
        self.assertEqual(fact.observed_at, self.history.sessions[0].observed_at)
        self.assertIsNone(fact.valid_from)
        self.assertIsNone(fact.valid_to)
        quality = client.extraction_reports[-1]
        self.assertEqual(quality['extracted_fact_records'], 0)
        self.assertEqual(quality['source_excerpt_records'], 1)
        self.assertEqual(quality['source_excerpt_fraction_characters'], 1)
        again, cached_usage = extract(self.history, self.config, client)
        self.assertEqual(facts, again)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(client.attempts, 2)
        self.assertEqual(client.extraction_reports[-1]['events'][0]['status'], 'source_excerpt_cache_hit')

    def test_fallback_cache_cannot_enter_strict_policy(self):
        client = Client(self.cache, TokenCounter(), transport=lambda *args: reply())
        extract(self.history, self.config, client)
        self.config['experiment']['extraction_failure_policy'] = 'error'
        with self.assertRaisesRegex(ValueError, 'bounded recovery'):
            extract(self.history, self.config, client)
        self.assertEqual(client.attempts, 4)

    def test_prior_strict_validated_chunks_are_reused_without_requests(self):
        self.config['experiment']['extraction_failure_policy'] = 'error'
        client = Client(self.cache, TokenCounter(), transport=lambda *args: reply('Atlas is Alice.'))
        facts, usage = extract(self.history, self.config, client)
        self.config['experiment']['extraction_failure_policy'] = 'source_excerpt'
        def no_network(*args):
            raise AssertionError('Validated legacy cache should be reused')
        reused = Client(self.cache, TokenCounter(), {'max_api_attempts': 0}, transport=no_network)
        again, cached_usage = extract(self.history, self.config, reused)
        self.assertEqual(facts, again)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(reused.attempts, 0)

    def test_mixed_split_cache_preserves_both_facts_and_unresolved_source(self):
        self.config['experiment']['extraction_split_depth'] = 1
        self.history.sessions[0].text = 'A' * 350 + '\n' + 'B' * 350
        def transport(url, headers, payload, timeout):
            source = json.loads(payload['messages'][1]['content'])['source']
            return reply('A' if 'A' in source else 'invented', 'length' if len(source) > 400 else 'stop')
        client = Client(self.cache, TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual([f.record_type for f in facts], ['fact', 'source_excerpt'])
        self.assertEqual(facts[1].value, 'B' * 350)
        self.assertEqual(usage.calls, 4)
        self.assertEqual(client.extraction_reports[-1]['source_excerpt_characters'], 350)
        again, cached_usage = extract(self.history, self.config, client)
        self.assertEqual(facts, again)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(client.attempts, 4)

    def test_network_and_budget_failures_are_not_masked(self):
        def offline(*args):
            raise URLError('offline')
        client = Client(self.cache, TokenCounter(), transport=offline)
        with self.assertRaisesRegex(RuntimeError, 'connection/timeout'):
            extract(self.history, self.config, client)
        client = Client(self.cache, TokenCounter(), {'max_api_attempts': 0}, transport=offline)
        with self.assertRaises(BudgetExceeded):
            extract(self.history, self.config, client)

    def test_null_scope_is_an_unspecified_optional_field(self):
        raw = {'facts': [{'entity': 'Atlas', 'attribute': 'owner', 'value': 'Alice', 'quote': 'Atlas is Alice.', 'scope': None}]}
        self.assertEqual(parse_facts(raw, 'Atlas is Alice.', 's', None, 0)[0].scope, '')
        raw['facts'][0]['scope'] = ['invalid']
        with self.assertRaisesRegex(ValueError, 'scope must be text'):
            parse_facts(raw, 'Atlas is Alice.', 's', None, 0)

    def test_model_cannot_assign_fallback_origin(self):
        raw = reply('Atlas is Alice.')
        content = json.loads(raw['choices'][0]['message']['content'])
        content['_source_excerpt'] = True
        content['facts'][0]['record_type'] = 'source_excerpt'
        raw['choices'][0]['message']['content'] = json.dumps(content)
        client = Client(self.cache, TokenCounter(), transport=lambda *args: raw)
        facts, _ = extract(self.history, self.config, client)
        self.assertEqual(facts[0].record_type, 'fact')

    def test_all_conditions_label_unresolved_source_and_obey_observation_cutoff(self):
        client = Client(self.cache, TokenCounter(), transport=lambda *args: reply())
        facts, _ = extract(self.history, self.config, client)
        store = FactCanvas(self.history, facts, TokenCounter())
        for condition in ('C0', 'C1', 'C2', 'C3'):
            view = store.retrieve('Atlas', QueryPlan(), condition, '2026-02-01')
            rendered = json.loads(view.text)
            self.assertEqual(rendered['status'], 'unresolved_source')
            self.assertEqual(rendered['record_type'], 'source_excerpt')
            self.assertEqual(view.retained_source_excerpt_records, 1)
            self.assertEqual(store.retrieve('Atlas', QueryPlan(), condition, '2025-01-01').text, '')

    def test_runner_reports_common_quality_and_monitor_counts_policy_cache(self):
        self.history.questions = [Question('q', 'Who owns Atlas?', ['Alice'])]
        dataset = self.root/'data.jsonl'
        write_histories([self.history], dataset, {})
        self.config['experiment']['conditions'] = ['C0', 'C1', 'C2', 'C3', 'raw_rag']
        def transport(url, headers, payload, timeout):
            if payload['messages'][0]['content'].startswith('Extract grounded'):
                return reply()
            result = reply()
            result['choices'][0]['message']['content'] = 'Alice'
            return result
        client = Client(self.cache, TokenCounter(), transport=transport)
        with redirect_stdout(io.StringIO()):
            summary = run(self.config, dataset, self.root/'run', client=client)
        self.assertTrue(summary['all_planned_successful'])
        for group in summary['groups']:
            expected = 0 if group['condition'] == 'raw_rag' else 1
            self.assertEqual(group['mean_stored_source_excerpt_records'], expected)
            if expected:
                self.assertEqual(group['mean_source_excerpt_fraction_characters'], 1)
        manifest = json.loads((self.root/'run/manifest.json').read_text())
        keys = extraction_keys(manifest, dataset)
        display = snapshot(self.root/'run', manifest, keys, self.root/'cache.sqlite')
        self.assertIn('1/1 unique original chunks completed/cached', display)
        self.assertIn('Last extraction event', display)


if __name__ == '__main__':
    unittest.main()
