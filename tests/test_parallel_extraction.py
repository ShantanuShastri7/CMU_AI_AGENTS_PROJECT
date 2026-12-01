from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.extract import extract
from memory_canvas.memory import rank, words
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import BudgetExceeded, History, Session


class ParallelExtractionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.config = {'models': {'reader': {'base_url': 'https://example.invalid/v1', 'model': 'fake'}},
                       'experiment': {'extraction_workers': 4}}
        self.history = History('h', 'demo', [Session(f's-{i}', f'Original source {i}.') for i in range(6)], [])

    def cache(self, name):
        cache = Cache(self.root/name)
        self.addCleanup(cache.db.close)
        return cache

    @staticmethod
    def reply(source):
        content = {'facts': [{'entity': source['source_id'], 'attribute': 'description',
                             'value': source['source'], 'quote': source['source']}]}
        return {'choices': [{'message': {'role': 'assistant', 'content': json.dumps(content)}, 'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 100, 'completion_tokens': 20}}

    def test_parallel_results_and_logical_cost_match_serial_source_order(self):
        barrier = threading.Barrier(4)
        lock = threading.Lock()
        active = maximum = 0
        finished = []
        def transport(url, headers, payload, timeout):
            nonlocal active, maximum
            source = json.loads(payload['messages'][1]['content'])
            index = int(source['source_id'].split('-')[1])
            with lock:
                active += 1
                maximum = max(maximum, active)
            if index < 4:
                barrier.wait(timeout=3)
                time.sleep((4-index)*.005)
            with lock:
                active -= 1
                finished.append(index)
            return self.reply(source)
        client = Client(self.cache('parallel.sqlite'), TokenCounter(), transport=transport)
        parallel, parallel_usage = extract(self.history, self.config, client)
        self.assertEqual(maximum, 4)
        self.assertNotEqual(finished, list(range(6)))
        self.assertEqual([f.ordinal for f in parallel], list(range(6)))
        self.assertEqual([f.source_id for f in parallel], [f's-{i}' for i in range(6)])
        self.assertEqual(client.attempts, 6)
        self.assertEqual(client.physical_usage.input_tokens, 600)
        self.assertEqual(client.logical_usage.output_tokens, 120)
        self.config['experiment']['extraction_workers'] = 1
        serial_client = Client(self.cache('serial.sqlite'), TokenCounter(),
            transport=lambda url, headers, payload, timeout: self.reply(json.loads(payload['messages'][1]['content'])))
        serial, serial_usage = extract(self.history, self.config, serial_client)
        self.assertEqual([asdict(f) for f in parallel], [asdict(f) for f in serial])
        self.assertEqual(parallel_usage, serial_usage)

    def test_serial_checkpoints_reused_in_parallel_with_zero_api_budget(self):
        cache = self.cache('shared.sqlite')
        self.config['experiment']['extraction_workers'] = 1
        serial_client = Client(cache, TokenCounter(),
            transport=lambda url, headers, payload, timeout: self.reply(json.loads(payload['messages'][1]['content'])))
        serial, usage = extract(self.history, self.config, serial_client)
        self.config['experiment']['extraction_workers'] = 4
        def forbidden(*args):
            raise AssertionError('Cache reuse must make no request')
        reused = Client(cache, TokenCounter(), {'max_api_attempts': 0}, transport=forbidden)
        parallel, cached_usage = extract(self.history, self.config, reused)
        self.assertEqual(serial, parallel)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(reused.attempts, 0)

    def test_slow_earliest_chunk_does_not_block_worker_refill(self):
        later_started = threading.Event()
        def transport(url, headers, payload, timeout):
            source = json.loads(payload['messages'][1]['content'])
            if source['source_id'] == 's-0':
                # A scheduler that waits for source zero before refilling its
                # initial four slots cannot start source four to release it.
                if not later_started.wait(timeout=3):
                    raise AssertionError('Worker refill was blocked by source zero')
            elif source['source_id'] == 's-4':
                later_started.set()
            return self.reply(source)
        client = Client(self.cache('continuous.sqlite'), TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client)
        self.assertTrue(later_started.is_set())
        self.assertEqual([f.source_id for f in facts], [f's-{i}' for i in range(6)])
        self.assertEqual([f.ordinal for f in facts], list(range(6)))
        self.assertEqual(usage.calls, 6)

    def test_eight_workers_preserve_cached_facts_and_source_order(self):
        self.history.sessions = [Session(f's-{i}', f'Original source {i}.') for i in range(12)]
        client = Client(self.cache('eight.sqlite'), TokenCounter(),
            transport=lambda url, headers, payload, timeout: self.reply(json.loads(payload['messages'][1]['content'])))
        four, usage = extract(self.history, self.config, client)
        self.config['experiment']['extraction_workers'] = 8
        eight, cached_usage = extract(self.history, self.config, client)
        self.assertEqual(four, eight)
        self.assertEqual(usage, cached_usage)
        self.assertEqual(client.attempts, 12)

    def test_eight_requests_can_run_concurrently_without_exceeding_worker_bound(self):
        self.history.sessions = [Session(f's-{i}', f'Original source {i}.') for i in range(16)]
        self.config['experiment']['extraction_workers'] = 8
        barrier = threading.Barrier(8)
        lock = threading.Lock()
        active = maximum = 0
        def transport(url, headers, payload, timeout):
            nonlocal active, maximum
            source = json.loads(payload['messages'][1]['content'])
            index = int(source['source_id'].split('-')[1])
            with lock:
                active += 1
                maximum = max(maximum, active)
            if index < 8:
                barrier.wait(timeout=3)
            with lock:
                active -= 1
            return self.reply(source)
        client = Client(self.cache('eight-concurrent.sqlite'), TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual(maximum, 8)
        self.assertEqual(client.attempts, 16)
        self.assertEqual(usage.calls, 16)
        self.assertEqual([f.source_id for f in facts], [f's-{i}' for i in range(16)])

    def test_duplicate_root_chunks_share_one_inflight_extraction(self):
        self.history.sessions = [Session('s', 'A'*100 + '\n' + 'A'*100)]
        self.config['experiment']['extraction_chunk_chars'] = 100
        def transport(url, headers, payload, timeout):
            time.sleep(.01)
            return self.reply(json.loads(payload['messages'][1]['content']))
        client = Client(self.cache('duplicates.sqlite'), TokenCounter(), transport=transport)
        facts, usage = extract(self.history, self.config, client)
        self.assertEqual(len(facts), 2)
        self.assertEqual(client.attempts, 1)
        # Each source occurrence keeps its logical charge, just as a serial hit.
        self.assertEqual(usage.calls, 2)
        self.assertNotEqual(facts[0].id, facts[1].id)

    def test_parallel_attempt_cap_is_shared_not_per_worker(self):
        client = Client(self.cache('attempt-limit.sqlite'), TokenCounter(), {'max_api_attempts': 2},
            transport=lambda url, headers, payload, timeout: self.reply(json.loads(payload['messages'][1]['content'])))
        with self.assertRaises(BudgetExceeded):
            extract(self.history, self.config, client)
        self.assertEqual(client.attempts, 2)
        self.assertEqual(client.physical_usage.calls, 2)
        self.assertEqual(client.extraction_reports[-1]['status'], 'incomplete')

    def test_parallel_token_reservations_share_one_budget(self):
        counter = TokenCounter()
        settings = self.config['models']['reader'] | {'max_tokens': 20}
        messages = [{'role': 'user', 'content': 'fixed input'}]
        reserve = counter.messages(messages) + 20
        client = Client(self.cache('token-limit.sqlite'), counter, {'max_reserved_tokens': 2*reserve},
                        transport=lambda *args: self.reply({'source_id': 's', 'source': 'fixed input'}))
        def call(index):
            try:
                client.complete(settings, messages, role='extractor', nonce=index)
                return True
            except BudgetExceeded:
                return False
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(call, range(10)))
        self.assertEqual(sum(results), 2)
        self.assertEqual(client.attempts, 2)
        self.assertEqual(client.reserved_tokens, 2*reserve)

    def test_invalid_worker_count_fails_before_requests(self):
        self.config['experiment']['extraction_workers'] = 0
        client = Client(self.cache('invalid.sqlite'), TokenCounter(), {'max_api_attempts': 0})
        with self.assertRaisesRegex(ValueError, 'extraction_workers'):
            extract(self.history, self.config, client)


class RetrievalTokenizationTests(unittest.TestCase):
    def test_snake_case_and_compact_model_names_share_query_tokens(self):
        self.assertEqual(words('AcmeBand7_usage_duration'), words('AcmeBand 7 usage duration'))
        self.assertEqual(words('head_of_state'), words('head-of-state'))
        self.assertEqual(words('Café_2'), ['café', '2'])

    def test_relevant_snake_case_fact_beats_incidental_number_match(self):
        documents = ['User acmeband7_usage_duration nine months', 'Restaurant Michelin stars 7']
        self.assertEqual(rank('How long have I used my AcmeBand 7?', documents)[0], 0)


if __name__ == '__main__':
    unittest.main()
