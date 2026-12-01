from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from memory_canvas.api import Client
from memory_canvas.data import load_histories, read_json, write_histories
from memory_canvas.judge import judge
from memory_canvas.metrics import read_results
from memory_canvas.types import History, Question, Session, digest
from scripts.make_research_splits import build_splits, main as split_main


class ResearchWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.histories = [History(f'h{i}', 'demo', [Session(f's{i}', f'Context {i}')],
            [Question(f'q{i}-{j}', f'Question {i} number {j}', ['answer'], category=f'cat{j%2}') for j in range(4)])
            for i in range(8)]
        self.data = self.root / 'data.jsonl'
        write_histories(self.histories, self.data, {})

    def test_longmemeval_histories_disjoint_and_full_sources_unchanged(self):
        dev, test = build_splits(self.data, 4, 8, 42, history_disjoint=True)
        self.assertFalse(set(dev['history_ids']) & set(test['history_ids']))
        self.assertEqual(len(test['question_ids']), 8)
        self.assertEqual(test['dataset_sha256'], digest([h.to_dict() for h in self.histories]))

    def test_question_split_supports_shared_contexts_without_question_overlap(self):
        data = self.root / 'two-contexts.jsonl'
        write_histories(self.histories[:2], data, {})
        dev, test = build_splits(data, 2, 6, 42, history_disjoint=False)
        self.assertFalse(set(dev['question_ids']) & set(test['question_ids']))
        self.assertIn('shared_full_histories', test['split_policy'])

    def test_jsonl_unicode_separators_inside_histories_are_preserved(self):
        text = 'before\u0085middle\u2028another\u2029after'
        histories = self.histories[:2]
        histories[0].sessions[0].text = text
        histories[1].questions[0].text = text
        write_histories(histories, self.data, {})
        loaded = load_histories(self.data)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0].sessions[0].text, text)
        self.assertEqual(loaded[1].questions[0].text, text)

    def test_jsonl_unicode_separators_inside_predictions_are_preserved(self):
        text = 'answer\u0085continued\u2028and\u2029finished'
        path = self.root/'results.jsonl'
        rows = [{'prediction': text}, {'prediction': 'second answer'}]
        path.write_text('\n'.join(json.dumps(row, ensure_ascii=False) for row in rows)+'\n', encoding='utf-8')
        self.assertEqual(read_results(path), rows)
        self.assertEqual(read_json(path), rows)

    def test_repeated_source_session_at_different_dates_is_preserved(self):
        from memory_canvas.memory import FactCanvas
        from memory_canvas.tokens import TokenCounter
        from memory_canvas.types import QueryPlan
        h = self.histories[0]
        h.sessions = [Session('shared', 'Same conversation', '2026-01-01'),
                      Session('shared', 'Same conversation', '2026-06-01')]
        write_histories([h], self.data, {})
        loaded = load_histories(self.data)[0]
        self.assertEqual(len(loaded.sessions), 2)
        view = FactCanvas(loaded, [], TokenCounter()).retrieve('conversation', QueryPlan(), 'full_history', None)
        self.assertEqual(len(set(view.retained_ids)), 2)

    def test_repeated_source_id_at_same_timestamp_is_rejected(self):
        h = self.histories[0]
        h.sessions = [Session('shared', 'First text', '2026-01-01'),
                      Session('shared', 'Conflicting text', '2026-01-01')]
        write_histories([h], self.data, {})
        with self.assertRaisesRegex(ValueError, 'Duplicate source observation'):
            load_histories(self.data)

    def test_frozen_selections_cannot_be_overwritten(self):
        args = ['--facts', str(self.data), '--lme', str(self.data), '--facts-dev', '2', '--facts-test', '4',
                '--lme-dev', '2', '--lme-test', '4', '--output-dir', str(self.root/'selections')]
        with redirect_stdout(io.StringIO()):
            split_main(args)
            split_main(args)
        with self.assertRaises(ValueError):
            split_main(args + ['--seed', '99'])

    def judge_fixture(self):
        h = self.histories[0]
        for q in h.questions:
            q.metric = 'longmemeval_judge_required'
        write_histories([h], self.data, {})
        run_dir = self.root / 'run'
        run_dir.mkdir()
        (run_dir/'manifest.json').write_text(json.dumps({'selected_question_ids': [q.id for q in h.questions],
            'dataset_sha256': digest([h.to_dict()])}))
        (run_dir/'results.jsonl').write_text(''.join(json.dumps({'question_id': q.id, 'condition': 'C2',
            'metric': q.metric, 'prediction': 'answer', 'status': 'ok'})+'\n' for q in h.questions))
        upstream = self.root/'evaluate_qa.py'
        upstream.write_text('def get_anscheck_prompt(task, question, answer, response, abstention=False):\n    return "Please judge: " + question + answer + response\n')
        config = {'models': {'reader': {'base_url': 'https://example.invalid/v1', 'model': 'fake'}}}
        return run_dir, upstream, config

    def test_judge_fails_fast_on_invalid_response_and_retries_fresh(self):
        run_dir, upstream, config = self.judge_fixture()
        state = {'invalid': True, 'calls': 0}
        def transport(*args):
            state['calls'] += 1
            return {'choices': [{'message': {'role': 'assistant', 'content': 'maybe' if state['invalid'] else 'yes'}, 'finish_reason': 'stop'}]}
        def make_client(cache, counter, budget):
            return Client(cache, counter, budget, transport=transport)
        output = run_dir/'judgments.jsonl'
        with patch('memory_canvas.judge.Client', side_effect=make_client):
            with self.assertRaisesRegex(ValueError, 'complete yes/no'):
                judge(config, self.data, run_dir, upstream, output, self.root/'judge.sqlite')
            self.assertEqual(state['calls'], 1)
            state['invalid'] = False
            result = judge(config, self.data, run_dir, upstream, output, self.root/'judge.sqlite')
        self.assertTrue(result['all_planned_judged'])
        self.assertEqual(result['successful_judgments'], 4)

    def test_judge_budget_returns_incomplete_coverage(self):
        run_dir, upstream, config = self.judge_fixture()
        config['budget'] = {'max_api_attempts': 0}
        with redirect_stdout(io.StringIO()):
            result = judge(config, self.data, run_dir, upstream, run_dir/'judgments.jsonl', self.root/'judge.sqlite')
        self.assertFalse(result['all_planned_judged'])
        self.assertEqual(result['successful_judgments'], 0)


if __name__ == '__main__':
    unittest.main()
