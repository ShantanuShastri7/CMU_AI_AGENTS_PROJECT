from __future__ import annotations

from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Lock, Thread
import time
import unittest
from unittest.mock import patch

from memory_canvas.config import load_config
from memory_canvas.data import write_histories
from memory_canvas.extract import PLAN_PROMPT
from memory_canvas.metrics import latest_results, read_results
from memory_canvas.reader import ACTION_METRIC
from memory_canvas.runner import run
from memory_canvas.types import History, Question, Session

ROOT = Path(__file__).resolve().parents[1]


class Provider(BaseHTTPRequestHandler):
    """Gives a different plan every time, so asking the planner the same thing twice gets different plans."""
    lock, planned, requests = Lock(), [], 0

    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        user = json.loads(payload['messages'][1]['content'])
        with Provider.lock:
            Provider.requests += 1
            if payload['messages'][0]['content'] == PLAN_PROMPT:
                Provider.planned.append((user['question'], user['question_date']))
                text = json.dumps({'mode': 'current', 'as_of': None, 'terms': f'plan {len(Provider.planned)}'})
            else:
                text = json.dumps({'facts': []}) if 'source' in user else 'Basil'
        if payload['messages'][0]['content'] == PLAN_PROMPT:
            time.sleep(.2)  # so that pieces running at once would all ask before any reply is saved
        if payload.get('tools'):
            message = {'content': None, 'tool_calls': [{'id': 'c', 'type': 'function', 'function': {
                'name': 'clarify_location', 'arguments': '{}'}}]}
        else:
            message = {'content': text}
        body = json.dumps({'choices': [{'message': message, 'finish_reason': 'tool_calls' if payload.get('tools') else
                                        'stop'}], 'usage': {'prompt_tokens': 5, 'completion_tokens': 5}}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class WarmPlannerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Provider)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        Provider.planned, Provider.requests = [], 0
        # Six timelines ask the same two questions on the same date.
        histories = [History(f'h{i}', 'test', [Session(f'h{i}-s0', f'User: note {i}.', '2033-01-01')],
                             [Question(f'h{i}-during', 'Any good ramen nearby?', ['clarify_location'], 'during',
                                       '2033-01-05', ACTION_METRIC),
                              Question(f'h{i}-durable', 'What is my dog named?', ['Basil'], 'durable', '2033-01-05',
                                       'exact_match')]) for i in range(6)]
        self.data, self.cache = self.root / 'data.jsonl', self.root / 'cache.sqlite'
        write_histories(histories, self.data, {})
        self.environment = {'CBT_BASE_URL': f'http://127.0.0.1:{self.server.server_port}/v1',
                            'CBT_API_KEY': 'test-only', 'FRESHNESS_MODEL': 'fake'}
        self.config = ROOT / 'configs/pipeline_fix/r2_e0.toml'

    def script(self, name, *extra):
        result = subprocess.run([sys.executable, str(ROOT / f'scripts/{name}.py'), '--config', str(self.config),
                                 '--data', str(self.data), '--cache', str(self.cache), *map(str, extra)],
                                capture_output=True, text=True, env={**os.environ, **self.environment})
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.strip().split('\n')[-1])

    def test_each_planner_request_is_sent_once_and_the_official_run_sends_nothing(self):
        report = self.script('warm_planner', '--work-dir', self.root / 'planner', '--workers', 6)
        self.assertEqual((report['planner_requests'], report['different_planner_requests'], report['attempts'],
                          report['cache_entries_added'], report['failed_requests']), (12, 2, 2, 2, 0))
        again = self.script('warm_planner', '--work-dir', self.root / 'planner', '--workers', 6)
        self.assertEqual((again['attempts'], again['cache_entries_added']), (0, 0))
        calls = [i['physical_api_attempts'] for path in (self.root / 'planner').rglob('invocations.jsonl')
                 for i in read_results(path)]
        self.assertEqual(sorted(calls), [0, 0, 1, 1])  # counted for the usage scripts, in both sessions

        warm = self.script('warm_cache', '--work-dir', self.root / 'warm', '--shards', 6, '--workers', 6)
        self.assertEqual((warm['failed_rows'], warm['rows']), (0, 12))
        self.assertEqual(len(Provider.planned), 2)
        self.assertEqual(len(set(Provider.planned)), 2)
        sent = Provider.requests
        with patch.dict(os.environ, self.environment), redirect_stdout(io.StringIO()):
            summary = run(load_config(self.config), self.data, self.root / 'official', self.cache)
        self.assertTrue(summary['all_planned_successful'])
        self.assertEqual(Provider.requests, sent)
        terms = {}
        for row in latest_results(self.root / 'official/results.jsonl'):
            terms.setdefault(row['category'], set()).add(row['plan']['terms'])
        self.assertEqual({len(found) for found in terms.values()}, {1})  # one plan per question, in every timeline

    def test_configs_without_the_planner_are_refused(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/warm_planner.py'), '--config',
                                 str(ROOT / 'configs/pipeline_fix/r0_e0.toml'), '--data', str(self.data), '--cache',
                                 str(self.cache), '--work-dir', str(self.root / 'planner')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('does not use the LLM planner', result.stderr)


if __name__ == '__main__':
    unittest.main()
