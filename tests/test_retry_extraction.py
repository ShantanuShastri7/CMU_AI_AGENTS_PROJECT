from __future__ import annotations

from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config
from memory_canvas.data import write_histories
from memory_canvas.freshness_suite import build_trust_stories
from memory_canvas.metrics import latest_results, read_results
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('retry_extraction', ROOT / 'scripts/retry_extraction.py')
retry_extraction = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retry_extraction)


class Provider:
    """Gives one message's fact a null scope while `broken`, as happened in the phase 3 test."""
    def __init__(self, message):
        self.message, self.broken, self.extracted = message, True, []

    def __call__(self, url, headers, payload, timeout):
        if payload.get('tools'):
            call = {'id': 'c', 'type': 'function', 'function': {'name': 'clarify_location', 'arguments': '{}'}}
            message, finish = {'role': 'assistant', 'content': None, 'tool_calls': [call]}, 'tool_calls'
        else:
            source = json.loads(payload['messages'][1]['content'])
            self.extracted.append(source['source_id'])
            scope = None if self.broken and source['source_id'] == self.message else 'default'
            fact = dict(entity='user', attribute='note', value='x', quote=source['source'], scope=scope)
            message, finish = {'role': 'assistant', 'content': json.dumps({'facts': [fact]})}, 'stop'
        return {'choices': [{'message': message, 'finish_reason': finish}],
                'usage': {'prompt_tokens': 10, 'completion_tokens': 2}}


class RetryExtractionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.stories = build_trust_stories('test', 1, 1)[:2]
        write_histories(self.stories, self.root / 'data.jsonl', {})
        self.config_path = ROOT / 'configs/trust_curve/baseline.toml'
        self.config = load_config(self.config_path)
        self.config['models']['reader'].update(base_url='https://example.invalid/v1', base_url_env='', model='fake',
                                               model_env='', api_key_env='')
        # The tool must rebuild the same requests as the run, so it uses this config too.
        loader = patch.object(retry_extraction, 'load_config', lambda path: self.config)
        loader.start()
        self.addCleanup(loader.stop)
        self.sessions = [s.id for s in self.stories[0].sessions]
        self.provider = Provider(self.sessions[3])

    def run_once(self) -> bool:
        """Run or resume as the official runs do; return whether every answer succeeded."""
        cache = Cache(self.root / 'cache.sqlite')
        with redirect_stdout(io.StringIO()):
            summary = run(self.config, self.root / 'data.jsonl', self.root / 'run', retry_errors=True,
                          client=Client(cache, TokenCounter(), transport=self.provider))
        cache.db.close()
        return summary['all_planned_successful']

    def retry(self, *extra):
        arguments = ['--config', self.config_path, '--data', self.root / 'data.jsonl', '--cache',
                     self.root / 'cache.sqlite', '--run-dir', self.root / 'run', '--record', self.root / 'record.jsonl']
        with redirect_stdout(io.StringIO()) as out:
            code = retry_extraction.main([*map(str, arguments), *extra])
        return code, json.loads(out.getvalue())

    def saved(self) -> dict:
        db = sqlite3.connect(self.root / 'cache.sqlite')
        try:
            return dict(db.execute('SELECT key, value FROM cache'))
        finally:
            db.close()

    def statuses(self):
        return {(r['history_id'], r['status']) for r in latest_results(self.root / 'run/results.jsonl')}

    def test_only_the_failed_message_is_asked_again(self):
        self.assertFalse(self.run_once())
        self.assertEqual(self.statuses(), {(self.stories[0].id, 'error'), (self.stories[1].id, 'ok')})
        # Rerunning alone repeats the failure without sending anything, because both replies are saved.
        sent = len(self.provider.extracted)
        self.provider.broken = False
        self.assertFalse(self.run_once())
        self.assertEqual(len(self.provider.extracted), sent)

        before = self.saved()
        code, report = self.retry('--dry-run')
        self.assertEqual((code, report['saved_replies_removed']), (0, {self.sessions[3]: 2}))
        self.assertEqual(self.saved(), before)
        self.assertFalse((self.root / 'record.jsonl').exists())

        code, report = self.retry()
        self.assertEqual((code, report['failed_stories'], report['reasons']), (0, 1, {'Fact scope must be text': 1}))
        self.assertEqual(report['saved_replies_removed'], {self.sessions[3]: 2})  # the first reply and the recovery
        after = self.saved()
        gone = {key: value for key, value in before.items() if key not in after}
        self.assertEqual({**after, **gone}, before)  # nothing else changed
        self.assertEqual(len(gone), 2)
        self.assertTrue(all('\\"scope\\": null' in value for value in gone.values()))
        record, = read_results(self.root / 'record.jsonl')
        self.assertEqual(record['replies'], {key: json.loads(value) for key, value in gone.items()})
        self.assertEqual((record['story'], record['message'], record['round']),
                         (self.stories[0].id, self.sessions[3], 1))

        # The rerun asks for that message, then for the later ones that were never reached.
        self.assertTrue(self.run_once())
        self.assertEqual(self.provider.extracted[sent:], self.sessions[3:])
        self.assertEqual(self.statuses(), {(s.id, 'ok') for s in self.stories})
        self.assertEqual(self.retry()[0], 1)  # nothing is left to ask again

    def test_a_message_is_not_asked_again_past_the_limit(self):
        self.assertFalse(self.run_once())
        with patch.object(retry_extraction, 'LIMIT', 2):
            for attempt in (1, 2):
                self.assertEqual(self.retry()[0], 0)
                # Running the tool again before the rerun changes nothing and uses no round.
                code, report = self.retry()
                self.assertEqual((code, report['saved_replies_removed']), (0, {}))
                self.assertEqual(report['a_rerun_tries_again_anyway'], [self.sessions[3]])
                self.assertEqual(len(read_results(self.root / 'record.jsonl')), attempt)
                sent = len(self.provider.extracted)
                self.assertFalse(self.run_once())
                self.assertEqual(self.provider.extracted[sent:], [self.sessions[3]] * 2)
            before = self.saved()
            code, report = self.retry()
        self.assertEqual((code, report['already_asked_again_2_times']), (1, [self.sessions[3]]))
        self.assertEqual(self.saved(), before)

    def test_it_stops_if_the_saved_replies_do_not_show_the_recorded_failure(self):
        self.assertFalse(self.run_once())
        path = self.root / 'run/results.jsonl'
        path.write_text(path.read_text().replace('Fact scope must be text', 'Fact must be an object'))
        before = self.saved()
        with self.assertRaisesRegex(RuntimeError, 'fails in a different way'):
            self.retry()
        self.assertEqual(self.saved(), before)


if __name__ == '__main__':
    unittest.main()
