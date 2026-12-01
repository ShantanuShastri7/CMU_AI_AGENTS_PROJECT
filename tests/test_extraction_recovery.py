from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.extract import extract
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import History, Session, Usage


def response(quote='Atlas is Alice.', finish='stop'):
    text = json.dumps({'facts': [{'entity': 'Atlas', 'attribute': 'owner', 'value': 'Alice', 'quote': quote}]})
    return {'choices': [{'message': {'role': 'assistant', 'content': text}, 'finish_reason': finish}],
            'usage': {'prompt_tokens': 100, 'completion_tokens': 20}}


class ExtractionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cache = Cache(Path(self.tmp.name) / 'cache.sqlite')
        self.addCleanup(self.cache.db.close)
        self.config = {'models': {'reader': {'base_url': 'https://example.invalid/v1', 'model': 'fake'}},
                       'experiment': {'extraction': 'llm', 'extraction_repairs': 1, 'extraction_min_chunk_chars': 100}}
        self.history = History('h', 'demo', [Session('s', 'Atlas is Alice.')], [])

    def test_quote_repair_and_validated_checkpoint_preserve_logical_cost(self):
        payloads = []
        def transport(url, headers, payload, timeout):
            payloads.append(payload)
            return response('Not in source.' if len(payloads) == 1 else 'Atlas is Alice.')
        client = Client(self.cache, TokenCounter(), transport=transport)
        first, usage = extract(self.history, self.config, client)
        self.assertEqual(len(first), 1)
        self.assertEqual(usage.input_tokens, 200)
        self.assertEqual(client.attempts, 2)
        self.assertIn('repair_instruction', payloads[1]['messages'][1]['content'])
        second, cached_usage = extract(self.history, self.config, client)
        self.assertEqual(first, second)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(client.attempts, 2)
        self.assertEqual(client.extraction_reports[-1]['events'][0]['status'], 'validated_cache_hit')

    def test_permanent_bad_quote_fails_and_can_retry_fresh_next_invocation(self):
        state = {'bad': True}
        client = Client(self.cache, TokenCounter(), transport=lambda *args: response('invented' if state['bad'] else 'Atlas is Alice.'))
        with self.assertRaisesRegex(ValueError, 'bounded recovery'):
            extract(self.history, self.config, client)
        self.assertEqual(client.attempts, 2)
        self.assertEqual(client.extraction_reports[-1]['status'], 'incomplete')
        state['bad'] = False
        facts, _ = extract(self.history, self.config, client)
        self.assertEqual(len(facts), 1)
        self.assertEqual(client.attempts, 3)

    def test_truncated_output_splits_and_accounts_parent_and_children(self):
        self.history.sessions[0].text = ('A' * 350) + '\n' + ('B' * 350)
        def transport(url, headers, payload, timeout):
            source = json.loads(payload['messages'][1]['content'])['source']
            if len(source) > 400:
                return response('A', finish='length')
            return response('A' if 'A' in source else 'B')
        client = Client(self.cache, TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual(len(facts), 2)
        self.assertEqual(client.attempts, 3)
        self.assertEqual(usage.input_tokens, 300)
        again, cached_usage = extract(self.history, self.config, client)
        self.assertEqual(facts, again)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(client.attempts, 3)

    def test_successful_sibling_survives_failed_split_child(self):
        self.history.sessions[0].text = ('A' * 350) + '\n' + ('B' * 350)
        state = {'bad': True, 'a_calls': 0}
        def transport(url, headers, payload, timeout):
            source = json.loads(payload['messages'][1]['content'])['source']
            if len(source) > 400:
                return response('A', finish='length')
            if 'A' in source:
                state['a_calls'] += 1
                return response('A')
            return response('invented' if state['bad'] else 'B')
        client = Client(self.cache, TokenCounter(), transport=transport)
        with self.assertRaises(ValueError):
            extract(self.history, self.config, client)
        state['bad'] = False
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual(len(facts), 2)
        self.assertEqual(state['a_calls'], 1)
        self.assertEqual(usage.calls, 3)

    def test_split_depth_is_bounded(self):
        self.history.sessions[0].text = 'A' * 1000
        self.config['experiment']['extraction_split_depth'] = 0
        client = Client(self.cache, TokenCounter(), transport=lambda *args: response('A', finish='length'))
        with self.assertRaises(ValueError):
            extract(self.history, self.config, client)
        self.assertEqual(client.attempts, 2)

    def test_invalid_quote_splits_after_repairs_and_preserves_cost(self):
        self.history.sessions[0].text = ('A' * 350) + '\n' + ('B' * 350)
        events = []
        def transport(url, headers, payload, timeout):
            self.assertEqual(events[-1]['status'], 'request')
            source = json.loads(payload['messages'][1]['content'])['source']
            return response('invented' if len(source) > 400 else ('A' if 'A' in source else 'B'))
        client = Client(self.cache, TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client, progress=events.append)
        self.assertEqual(len(facts), 2)
        self.assertEqual(client.attempts, 4)
        self.assertEqual(usage.input_tokens, 400)
        self.assertEqual([e['repair_attempt'] for e in events if e['status'] == 'invalid'], [0, 1])
        self.assertEqual([e['reason'] for e in events if e['status'] == 'split'], ['validation_repairs_exhausted'])
        again, cached_usage = extract(self.history, self.config, client)
        self.assertEqual(facts, again)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(client.attempts, 4)

    def test_invalid_quote_cannot_split_beyond_depth_limit(self):
        self.history.sessions[0].text = 'A' * 1000
        self.config['experiment']['extraction_split_depth'] = 0
        client = Client(self.cache, TokenCounter(), transport=lambda *args: response('invented'))
        with self.assertRaisesRegex(ValueError, 'bounded recovery'):
            extract(self.history, self.config, client)
        self.assertEqual(client.attempts, 2)
        self.assertFalse(any(e['status'] == 'split' for e in client.extraction_reports[-1]['events']))

    def test_permanent_invalid_json_uses_split_fallback(self):
        self.history.sessions[0].text = ('A' * 350) + '\n' + ('B' * 350)
        def transport(url, headers, payload, timeout):
            source = json.loads(payload['messages'][1]['content'])['source']
            raw = response('A' if 'A' in source else 'B')
            if len(source) > 400:
                raw['choices'][0]['message']['content'] = '{broken'
            return raw
        client = Client(self.cache, TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual(len(facts), 2)
        self.assertEqual(usage.calls, 4)

    def test_invalid_json_recovers(self):
        state = {'calls': 0}
        def transport(*args):
            state['calls'] += 1
            raw = response()
            if state['calls'] == 1:
                raw['choices'][0]['message']['content'] = '{not json'
            return raw
        client = Client(self.cache, TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual(len(facts), 1)
        self.assertEqual(usage.calls, 2)


if __name__ == '__main__':
    unittest.main()
