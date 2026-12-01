from __future__ import annotations

from contextlib import redirect_stdout
import fcntl
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from scripts.continue_research import main


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.run = self.root/'test-lme'
        self.run.mkdir()
        (self.run/'manifest.json').write_text(json.dumps({'planned_records': 2,
            'config': {'budget': {'max_api_attempts': 500, 'max_reserved_tokens': 2000000}}}))
        self.args = ['test-lme', '--run-root', str(self.root), '--max-invocations', '2']

    def append(self, filename, row):
        with (self.run/filename).open('a') as handle:
            handle.write(json.dumps(row)+'\n')

    def invoke(self, runner):
        with redirect_stdout(io.StringIO()) as output:
            result = main(self.args, runner=runner)
        return result, output.getvalue()

    def test_budget_stops_resume_only_to_explicit_batch_limit(self):
        calls = []
        def runner(command, cwd, env):
            calls.append(command)
            self.assertEqual(env['CANVAS_RUN_ROOT'], str(self.root.resolve()))
            self.append('invocations.jsonl', {'state': 'budget_exhausted'})
            return SimpleNamespace(returncode=2)
        result, output = self.invoke(runner)
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 2)
        self.assertIn('1,000 physical API attempts', output)
        self.assertIn('Batch limit reached', output)

    def test_completion_stops_before_maximum_invocations(self):
        calls = []
        self.args[-1] = '4'
        def runner(*args, **kwargs):
            index = len(calls)
            calls.append(index)
            self.append('results.jsonl', {'question_id': str(index), 'condition': 'C0', 'status': 'ok'})
            self.append('invocations.jsonl', {'state': 'complete' if index else 'budget_exhausted'})
            return SimpleNamespace(returncode=0 if index else 2)
        result, _ = self.invoke(runner)
        self.assertEqual(result, 0)
        self.assertEqual(len(calls), 2)

    def test_old_budget_log_does_not_retry_a_startup_failure(self):
        self.append('invocations.jsonl', {'state': 'budget_exhausted'})
        calls = []
        def runner(*args, **kwargs):
            calls.append(1)
            return SimpleNamespace(returncode=2)
        result, _ = self.invoke(runner)
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 1)

    def test_answer_error_stops_even_when_invocation_hit_budget(self):
        calls = []
        def runner(*args, **kwargs):
            calls.append(1)
            self.append('results.jsonl', {'question_id': 'q', 'condition': 'C0', 'status': 'error'})
            self.append('invocations.jsonl', {'state': 'budget_exhausted'})
            return SimpleNamespace(returncode=2)
        result, _ = self.invoke(runner)
        self.assertEqual(result, 2)
        self.assertEqual(len(calls), 1)

    def test_completed_run_never_starts_a_child(self):
        for index in range(2):
            self.append('results.jsonl', {'question_id': str(index), 'condition': 'C0', 'status': 'ok'})
        def forbidden(*args, **kwargs):
            raise AssertionError('Completed run must not start a child')
        result, _ = self.invoke(forbidden)
        self.assertEqual(result, 0)

    def test_interrupt_does_not_start_another_invocation(self):
        calls = []
        def runner(*args, **kwargs):
            calls.append(1)
            raise KeyboardInterrupt
        result, _ = self.invoke(runner)
        self.assertEqual(result, 130)
        self.assertEqual(len(calls), 1)

    def test_existing_wrapper_lock_prevents_duplicate_child(self):
        def forbidden(*args, **kwargs):
            raise AssertionError('Locked run must not start a child')
        with (self.run/'continue.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result, _ = self.invoke(forbidden)
        self.assertEqual(result, 1)


if __name__ == '__main__':
    unittest.main()
