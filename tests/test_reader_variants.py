from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config, merge
from memory_canvas.data import load_histories, read_json, write_histories
from memory_canvas.memory import FactCanvas
from memory_canvas.metrics import read_results
from memory_canvas.reader import READER_PROMPT, answer
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import History, QueryPlan, Question, Session, digest, timestamp
from memory_canvas.variants import (AGE_SENTENCE, DOUBT_SENTENCE, EXPIRY_SENTENCE, VARIANTS,
                                    annotate_memory, parse_reply, system_prompt, with_age)

ROOT = Path(__file__).resolve().parents[1]
AGE_KEYS = {'age_days', 'age'}


def strip_ages(text):
    return [{k: v for k, v in json.loads(b).items() if k not in AGE_KEYS} for b in text.split('\n\n') if b]


def raw_history():
    sessions = [Session(f's{i}', f'user: note {i} about the Pittsburgh conference trip and hotel ' * 10,
                        timestamp(f'2026-0{1 + i}-01')) for i in range(5)]
    sessions.append(Session('undated', 'user: Pittsburgh conference without a date ' * 10, None))
    question = Question('q1', 'Where is my conference trip?', ['Pittsburgh'], 'knowledge-update', timestamp('2026-07-20'))
    return History('h-raw', 'demo', sessions, [question])


class Recorder:
    """Fake chat transport that records every payload and replies with a fixed text."""
    def __init__(self, reply='Pittsburgh'):
        self.reply, self.payloads = reply, []

    def __call__(self, url, headers, payload, timeout):
        self.payloads.append(payload)
        return {'choices': [{'message': {'role': 'assistant', 'content': self.reply}, 'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 10, 'completion_tokens': 2}}


class PromptTests(unittest.TestCase):
    def test_baseline_is_byte_identical(self):
        self.assertIs(system_prompt(READER_PROMPT, 'baseline'), READER_PROMPT)

    def test_neutral_removes_only_the_expiry_sentence(self):
        neutral = system_prompt(READER_PROMPT, 'neutral')
        self.assertNotIn('Do not infer that an old fact expired', neutral)
        self.assertEqual(neutral, READER_PROMPT.replace(EXPIRY_SENTENCE, ''))
        self.assertEqual(len(READER_PROMPT) - len(neutral), len(EXPIRY_SENTENCE))

    def test_variants_are_nested(self):
        age, doubt, confirm = (system_prompt(READER_PROMPT, v) for v in ('age', 'doubt', 'confirm'))
        self.assertIn(AGE_SENTENCE.strip(), age)
        self.assertNotIn(DOUBT_SENTENCE.strip(), age)
        self.assertIn(DOUBT_SENTENCE.strip(), doubt)
        self.assertIn('"UNSURE:"', doubt)
        self.assertNotIn('"CONFIRM:"', doubt)
        self.assertIn('"CONFIRM:"', confirm)
        for prompt in (age, doubt, confirm):
            self.assertNotIn('Do not infer that an old fact expired', prompt)

    def test_config_validates_variant(self):
        path = Path(tempfile.mkdtemp()) / 'bad.toml'
        path.write_text(f'extends = "{ROOT / "configs/demo.toml"}"\n[experiment]\nreader_variant = "maybe"\n')
        with self.assertRaises(ValueError):
            load_config(path)
        self.assertEqual(load_config(ROOT / 'configs/cbt/confirm.toml')['experiment']['reader_variant'], 'confirm')


class ReplyTests(unittest.TestCase):
    def test_tags(self):
        self.assertEqual(parse_reply('ANSWER: Boston', 'doubt'), ('ANSWER', 'Boston', False))
        self.assertEqual(parse_reply('UNSURE: Pittsburgh', 'confirm'), ('UNSURE', 'Pittsburgh', False))
        self.assertEqual(parse_reply('**CONFIRM:** Are you still in Pittsburgh?', 'confirm'),
                         ('CONFIRM', 'Are you still in Pittsburgh?', False))

    def test_untagged_or_disallowed_is_answer_and_format_miss(self):
        self.assertEqual(parse_reply('Pittsburgh', 'confirm'), ('ANSWER', 'Pittsburgh', True))
        self.assertEqual(parse_reply('CONFIRM: still there?', 'doubt'), ('ANSWER', 'CONFIRM: still there?', True))

    def test_other_variants_always_answer(self):
        for variant in ('baseline', 'neutral', 'age'):
            self.assertEqual(parse_reply('UNSURE: x', variant), ('ANSWER', 'UNSURE: x', None))


class AgeTests(unittest.TestCase):
    def test_age_fields_follow_observed_at(self):
        record = with_age({'source_id': 'a', 'observed_at': '2026-06-01T10:00:00+00:00', 'text': 't'},
                          '2026-07-20T09:00:00+00:00')
        self.assertEqual(list(record), ['source_id', 'observed_at', 'age_days', 'age', 'text'])
        self.assertEqual(record['age_days'], 48)
        self.assertEqual(record['age'], '48 days before this question')

    def test_undated_record_says_so(self):
        record = with_age({'source_id': 'a', 'observed_at': None, 'text': 't'}, '2026-07-20T00:00:00+00:00')
        self.assertNotIn('age_days', record)
        self.assertIn('no date', record['age'])
        self.assertIn('no date', with_age({'observed_at': '2026-01-01T00:00:00+00:00'}, None)['age'])

    def test_annotation_requires_aligned_ids(self):
        text = json.dumps({'observed_at': None}) + '\n\n' + json.dumps({'observed_at': None})
        with self.assertRaises(ValueError):
            annotate_memory(text, None, ['only-one'])


class RetrievalIdentityTests(unittest.TestCase):
    """Score changes must come from the reader, never from different evidence."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)

    def config(self, variant, condition='raw_rag'):
        return merge(load_config(ROOT / 'configs/demo.toml'), {'experiment': {
            'reader_variant': variant, 'conditions': [condition], 'memory_tokens': 600, 'top_k': 6},
            'models': {'reader': {'kind': 'openai', 'base_url': 'https://example.invalid/v1', 'model': 'fake',
                                  'base_url_env': 'UNUSED_BASE', 'model_env': 'UNUSED_MODEL', 'api_key_env': ''}}})

    def test_same_ids_order_and_records_in_all_variants(self):
        history = raw_history()
        store = FactCanvas(history, [], TokenCounter(), memory_tokens=600, top_k=6)
        question = history.questions[0]
        seen = {}
        for variant in VARIANTS:
            cache = Cache(self.path / f'{variant}.sqlite')
            self.addCleanup(cache.db.close)
            recorder = Recorder()
            client = Client(cache, TokenCounter(), transport=recorder)
            _, _, views, _, _ = answer(question, QueryPlan(terms=question.text), store, 'raw_rag', self.config(variant), client)
            memory = json.loads(recorder.payloads[0]['messages'][1]['content'])['memory']
            seen[variant] = (views[0].retained_ids, strip_ages(memory), memory)
        ids, records, _ = seen['baseline']
        self.assertGreater(len(ids), 1)
        self.assertGreater(views[0].dropped_records, 0)  # packing was binding
        for variant in VARIANTS:
            self.assertEqual(seen[variant][0], ids, variant)
            self.assertEqual(seen[variant][1], records, variant)
        self.assertNotIn('age', seen['neutral'][2])
        aged = [json.loads(b) for b in seen['age'][2].split('\n\n')]
        self.assertTrue(all('age' in r for r in aged))

    def test_runner_rows_keep_retained_ids_and_actions(self):
        history = raw_history()
        data = self.path / 'raw.jsonl'
        write_histories([history], data, {})
        replies = {'baseline': 'Pittsburgh', 'neutral': 'Pittsburgh', 'age': 'Pittsburgh',
                   'doubt': 'UNSURE: Pittsburgh', 'confirm': 'Pittsburgh, I think'}
        rows = {}
        for variant in VARIANTS:
            cache = Cache(self.path / f'run-{variant}.sqlite')
            self.addCleanup(cache.db.close)
            client = Client(cache, TokenCounter(), transport=Recorder(replies[variant]))
            with redirect_stdout(io.StringIO()):
                run(self.config(variant), data, self.path / variant, client=client)
            rows[variant] = read_results(self.path / variant / 'results.jsonl')[0]
        for variant in VARIANTS:
            self.assertEqual(rows[variant]['memory'][0]['retained_ids'], rows['baseline']['memory'][0]['retained_ids'])
            self.assertEqual(rows[variant]['reader_variant'], variant)
        self.assertEqual(rows['baseline']['action'], 'ANSWER')
        self.assertIsNone(rows['baseline']['format_miss'])
        self.assertEqual((rows['doubt']['action'], rows['doubt']['prediction']), ('UNSURE', 'Pittsburgh'))
        self.assertEqual(rows['doubt']['raw_prediction'], 'UNSURE: Pittsburgh')
        self.assertEqual((rows['confirm']['action'], rows['confirm']['format_miss']), ('ANSWER', True))
        saved = rows['age']['retrieved_contexts'][0]
        self.assertIn('age_days', saved)  # the saved context is what the reader saw

    def test_variants_unchanged_on_fact_conditions(self):
        """Condition-agnostic: the same variants run on C0-C3 (offline demo store)."""
        demo = load_config(ROOT / 'configs/demo.toml')
        for variant in VARIANTS:
            config = merge(demo, {'experiment': {'reader_variant': variant}})
            with redirect_stdout(io.StringIO()):
                summary = run(config, ROOT / 'data/fixtures/demo.jsonl', self.path / f'demo-{variant}',
                              self.path / 'demo.sqlite')
            self.assertTrue(summary['all_planned_successful'], variant)
        ids = {v: [(r['question_id'], r['condition'], r['memory'][0]['retained_ids'])
                   for r in read_results(self.path / f'demo-{v}' / 'results.jsonl')] for v in VARIANTS}
        for variant in VARIANTS:
            self.assertEqual(ids[variant], ids['baseline'])

    def test_fixture_digest_unchanged(self):
        manifest = json.loads((ROOT / 'data/fixtures/demo.jsonl.manifest.json').read_text())
        # write_histories hashes histories as written (before load-time date normalisation).
        histories = [History.from_dict(x) for x in read_json(ROOT / 'data/fixtures/demo.jsonl')]
        self.assertEqual(digest([h.to_dict() for h in histories]), manifest['content_sha256'])


if __name__ == '__main__':
    unittest.main()
