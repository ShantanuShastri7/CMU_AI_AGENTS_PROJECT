from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from memory_canvas.__main__ import main
from memory_canvas.api import Cache, Client
from memory_canvas.api import content
from memory_canvas.config import endpoint, load_config, resolve_model
from memory_canvas.tokens import TokenCounter

ROOT = Path(__file__).resolve().parents[1]


class ProviderRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.environment = {
            'OPENAI_BASE_URL': 'https://sail.example.invalid/v1',
            'OPENAI_API_KEY': 'sail-test-private', 'OPENAI_MODEL': 'reader-test-model',
            'FIREWORKS_API_KEY': 'fireworks-test-private', 'FIREWORKS_MODEL': 'judge-test-model'}

    def test_actual_chat_requests_keep_provider_keys_and_roles_separate(self):
        requests = []
        def transport(url, headers, payload, timeout):
            requests.append((url, dict(headers), payload['model']))
            return {'choices': [{'message': {'role': 'assistant', 'content': 'yes'}, 'finish_reason': 'stop'}]}
        cache = Cache(self.path/'cache.sqlite')
        self.addCleanup(cache.db.close)
        client = Client(cache, TokenCounter(), transport=transport)
        with patch.dict(os.environ, self.environment, clear=True):
            for role, filename in [('reader', 'research_all.toml'), ('extractor', 'research_all.toml'),
                                   ('judge', 'research_judge_fireworks.toml')]:
                settings = resolve_model(load_config(ROOT/'configs'/filename), role)
                client.complete(settings, [{'role': 'user', 'content': 'test'}], role=role)
        for url, headers, model in requests[:2]:
            self.assertEqual(url, 'https://sail.example.invalid/v1')
            self.assertEqual(headers['Authorization'], 'Bearer sail-test-private')
            self.assertEqual(model, 'reader-test-model')
        self.assertEqual(requests[2][0], 'https://api.fireworks.ai/inference/v1')
        self.assertEqual(requests[2][1]['Authorization'], 'Bearer fireworks-test-private')
        self.assertEqual(requests[2][2], 'judge-test-model')

    def test_judge_probe_retries_fresh_after_invalid_format(self):
        calls = []
        def transport(url, headers, payload, timeout):
            calls.append(payload)
            return {'choices': [{'message': {'role': 'assistant', 'content': 'maybe' if len(calls) == 1 else 'yes'},
                                 'finish_reason': 'stop'}]}
        args = ['probe', '--role', 'judge', '--config', str(ROOT/'configs/research_judge_fireworks.toml'),
                '--cache', str(self.path/'probes.sqlite')]
        with patch.dict(os.environ, self.environment, clear=True), patch.object(Client, '_http', side_effect=transport):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(args), 2)
                self.assertEqual(main(args), 0)
                self.assertEqual(main(args), 0)
        self.assertEqual(len(calls), 2)

    def test_sail_reader_and_extractor_send_nonreasoning_requests(self):
        requests = []
        def transport(url, headers, payload, timeout):
            requests.append(payload)
            return {'choices': [{'message': {'role': 'assistant', 'content': 'answer'}, 'finish_reason': 'stop'}]}
        cache = Cache(self.path/'sail-settings.sqlite')
        self.addCleanup(cache.db.close)
        client = Client(cache, TokenCounter(), transport=transport)
        with patch.dict(os.environ, self.environment, clear=True):
            config = load_config(ROOT/'configs/research_all.toml')
            for role in ('reader', 'extractor'):
                client.complete(resolve_model(config, role), [{'role': 'user', 'content': 'test'}], role=role)
        self.assertTrue(all(p['reasoning_effort'] == 'none' for p in requests))
        self.assertEqual(requests[0]['max_tokens'], 1024)
        self.assertEqual(requests[1]['max_tokens'], 2048)

    def test_reasoning_only_reader_response_is_not_cached_as_an_answer(self):
        calls = []
        def transport(*args):
            calls.append(1)
            if len(calls) == 1:
                return {'choices': [{'message': {'role': 'assistant', 'content': None, 'reasoning_content': 'test reasoning'},
                                     'finish_reason': 'length'}]}
            return {'choices': [{'message': {'role': 'assistant', 'content': 'answer'}, 'finish_reason': 'stop'}]}
        cache = Cache(self.path/'reader-retry.sqlite')
        self.addCleanup(cache.db.close)
        client = Client(cache, TokenCounter(), transport=transport)
        with patch.dict(os.environ, self.environment, clear=True):
            settings = resolve_model(load_config(ROOT/'configs/research_all.toml'), 'reader')
            first = client.complete(settings, [], role='reader')
            with self.assertRaisesRegex(ValueError, 'output allowance'):
                content(first)
            second = client.complete(settings, [], role='reader')
        self.assertFalse(second.cache_hit)
        self.assertEqual(content(second), 'answer')

    def test_example_placeholders_are_not_reported_as_configured(self):
        with patch.dict(os.environ, {**self.environment, 'FIREWORKS_MODEL': 'accounts/fireworks/models/replace-with-model-id'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'real model ID'):
                endpoint(resolve_model(load_config(ROOT/'configs/research_judge_fireworks.toml'), 'judge'))
        with patch.dict(os.environ, {**self.environment, 'FIREWORKS_API_KEY': 'replace-me'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'actual private API key'):
                endpoint(resolve_model(load_config(ROOT/'configs/research_judge_fireworks.toml'), 'judge'))

    def test_shell_doctor_judge_uses_fireworks_by_default_without_secrets_in_output(self):
        binary = self.path/'bin'
        binary.mkdir()
        (binary/'python').symlink_to(sys.executable)
        (binary/'uv').write_text('#!/bin/sh\n[ "$1" = run ] || exit 2\nshift\nexec "$@"\n')
        (binary/'uv').chmod(0o755)
        envfile = self.path/'judge.env'
        envfile.write_text('FIREWORKS_API_KEY=fireworks-test-private\nFIREWORKS_MODEL=judge-test-model\n')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CANVAS_', 'OPENAI_', 'FIREWORKS_'))}
        env.update(PATH=str(binary)+os.pathsep+env.get('PATH', ''), CANVAS_JUDGE_ENV_FILE=str(envfile))
        process = subprocess.run(['bash', str(ROOT/'scripts/research.sh'), 'doctor-judge'], env=env,
                                 capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        first = json.loads(process.stdout.splitlines()[0])
        self.assertEqual(first['role'], 'judge')
        self.assertEqual(first['endpoint'], 'https://api.fireworks.ai/inference/v1')
        self.assertNotIn('fireworks-test-private', process.stdout+process.stderr)


if __name__ == '__main__':
    unittest.main()
