from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config
from memory_canvas.data import write_histories
from memory_canvas.memory import FactCanvas
from memory_canvas.reader import ACTION_METRIC, ACTION_PROMPT, ACTION_TOOLS, READER_PROMPT, answer
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import Fact, History, QueryPlan, Question, Session, timestamp
from memory_canvas.variants import (PHASE2_VARIANTS, HINT_SENTENCE, STATUS_SENTENCE, VARIANTS, action_prompt,
                                    system_prompt, time_status, with_status)

ROOT = Path(__file__).resolve().parents[1]
NOW = '2027-05-20T00:00:00+00:00'


def record(start=None, end=None, recorded='2027-05-01'):
    return {'id': 'x', 'observed_at': timestamp(recorded), 'valid_from': timestamp(start), 'valid_to': timestamp(end),
            'status': 'applicable'}


class PromptTests(unittest.TestCase):
    def test_baseline_is_byte_identical_and_variants_are_nested(self):
        self.assertIs(action_prompt(ACTION_PROMPT, 'baseline'), ACTION_PROMPT)
        status = action_prompt(ACTION_PROMPT, 'status')
        self.assertEqual(status, ACTION_PROMPT + STATUS_SENTENCE)
        self.assertEqual(action_prompt(ACTION_PROMPT, 'status_hint'), status + HINT_SENTENCE)
        self.assertEqual(STATUS_SENTENCE.count('.'), 1)  # one sentence each
        self.assertEqual(HINT_SENTENCE.count('.'), 1)

    def test_phase_1_variants_do_not_apply_to_action_probes_and_vice_versa(self):
        for variant in set(VARIANTS) - {'baseline'}:
            with self.assertRaisesRegex(ValueError, 'text probes only'):
                action_prompt(ACTION_PROMPT, variant)
        for variant in ('status', 'status_hint'):
            self.assertIs(system_prompt(READER_PROMPT, variant), READER_PROMPT)

    def test_configs_differ_only_in_the_variant_and_from_raj_only_in_the_host(self):
        host = {'base_url', 'base_url_env', 'api_key_env', 'model_env', 'model', 'cache_namespace', 'retries',
                'max_tokens_field', 'extra_body'}
        configs = {v: load_config(ROOT / f'configs/freshness/{v}.toml') for v in PHASE2_VARIANTS}
        raj = load_config(ROOT / 'configs/retention_fireworks_reference.toml')
        for variant, config in configs.items():
            self.assertEqual(config['experiment'].pop('reader_variant'), variant)
            self.assertIs(config['experiment'].pop('require_complete_reader'), False)
            self.assertEqual(config, configs['baseline'])
            self.assertEqual(set(config['models']), set(raj['models']))
            for role, settings in config['models'].items():
                self.assertEqual({k: v for k, v in settings.items() if k not in host},
                                 {k: v for k, v in raj['models'][role].items() if k not in host})
            self.assertEqual(config['budget'], raj['budget'])
            self.assertEqual({k: v for k, v in config['experiment'].items() if k not in ('conditions', 'storage_bytes')},
                             {k: v for k, v in raj['experiment'].items()
                              if k not in ('conditions', 'require_complete_reader')})


    def test_the_supplementary_configs_change_only_the_conditions_and_top_k(self):
        for name in ('baseline', 'baseline_x3', 'status', 'status_x3', 'status_hint'):
            regular = load_config(ROOT / f'configs/freshness/{name}.toml')
            wide = load_config(ROOT / f'configs/freshness/top32_{name}.toml')
            self.assertEqual((wide['experiment'].pop('conditions'), wide['experiment'].pop('top_k')), (['C2'], 32))
            regular['experiment'].pop('conditions')
            self.assertEqual(regular['experiment'].pop('top_k'), 8)
            self.assertEqual(wide, regular)


class TimeStatusTests(unittest.TestCase):
    def test_every_rule(self):
        for expected, item in (
                ('upcoming, starts in 3 days', record('2027-05-23', '2027-05-30')),
                ('active now, day 1 of 7', record('2027-05-20', '2027-05-27')),
                ('active now, day 4 of 7', record('2027-05-17', '2027-05-24')),
                ('active now, day 7 of 7', record('2027-05-14', '2027-05-21')),
                ('ended today', record('2027-05-13', '2027-05-20')),  # end dates are exclusive, as in C2
                ('ended 1 day ago', record('2027-05-12', '2027-05-19')),
                ('no end date stated, recorded 19 days ago', record()),
                ('no end date stated, recorded 19 days ago', record('2027-05-02')),
                ('no end date stated, recorded 1 day ago', record(recorded='2027-05-19')),
                ('no end date stated, recorded today', record(recorded='2027-05-20')),
                ('no end date stated, recorded 19 days ago, starts in 1 day', record('2027-05-21')),
                ('active now, ends in 2 days', record(end='2027-05-22')),
                ('ended 2 days ago', record(end='2027-05-18')),
                ('unknown', record(recorded=None)),
                ('no end date stated, recording date unknown', record('2027-05-02', recorded=None))):
            self.assertEqual(time_status(item, NOW), expected)
        self.assertEqual(time_status(record(), None), 'unknown')

    def test_it_agrees_with_the_c2_date_check(self):
        from memory_canvas.memory import applicable
        for day in range(10, 32):
            now = timestamp(f'2027-05-{day}')
            fact = Fact('f', 'user', 'stay', 'Boston', 's', 'q', 0, '', 'set', timestamp('2027-05-01'),
                        timestamp('2027-05-14'), timestamp('2027-05-21'))
            status = time_status({k: getattr(fact, k) for k in ('observed_at', 'valid_from', 'valid_to')}, now)
            self.assertEqual(bool(applicable([fact], now)), status.startswith('active now'), (day, status))

    def test_a_predicted_end_date_counts_like_a_stated_one(self):
        predicted = {**record('2027-05-10'), 'valid_to': timestamp('2027-05-15'), 'valid_to_source': 'predicted'}
        self.assertEqual(time_status(predicted, NOW), 'ended 5 days ago')

    def test_only_one_field_is_added_after_the_dates(self):
        item = record('2027-05-17', '2027-05-24')
        marked = with_status(item, NOW)
        self.assertEqual(list(marked), ['id', 'observed_at', 'valid_from', 'valid_to', 'time_status', 'status'])
        marked.pop('time_status')
        self.assertEqual(marked, item)


class Recorder:
    """Fake transport: records every payload and always asks for the location."""
    def __init__(self):
        self.payloads = []

    def __call__(self, url, headers, payload, timeout):
        self.payloads.append(payload)
        message = {'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': 'c', 'type': 'function', 'function': {'name': 'clarify_location', 'arguments': '{}'}}]}
        if not payload.get('tools'):
            message = {'role': 'assistant', 'content': 'Boston'}
        return {'choices': [{'message': message, 'finish_reason': 'tool_calls' if payload.get('tools') else 'stop'}],
                'usage': {'prompt_tokens': 10, 'completion_tokens': 2}}


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        facts = [Fact(f'f{i:02}', 'user', f'detail {i:02}', 'Boston ' * 12, f's{i}', 'quote', i, '', 'set',
                      timestamp(f'2027-05-{1 + i:02}'), None if i % 2 else timestamp('2027-05-10'),
                      None if i % 2 else timestamp('2027-05-25')) for i in range(12)]
        sessions = [Session(f's{i}', 'text', timestamp(f'2027-05-{1 + i:02}')) for i in range(12)]
        self.action = Question('a', 'Any good ramen nearby?', ['clarify_location'], 'later', NOW, ACTION_METRIC)
        self.text = Question('t', 'Which city is it?', ['Boston'], 'historical', NOW, 'exact_match')
        self.history = History('h', 'test', sessions, [self.action, self.text])
        self.canvas = FactCanvas(self.history, facts, TokenCounter(), memory_tokens=700, top_k=8, storage_bytes=2400)

    def ask(self, question, variant, condition):
        config = load_config(ROOT / f'configs/freshness/{variant}.toml')
        config['models']['reader'] = {'base_url': 'https://example.invalid/v1', 'model': 'fake', 'api_key_env': ''}
        recorder = Recorder()
        cache = Cache(Path(self.tmp.name) / f'{question.id}-{variant}-{condition}.sqlite')
        self.addCleanup(cache.db.close)
        client = Client(cache, TokenCounter(), transport=recorder)
        result = answer(question, QueryPlan('current', None, question.text), self.canvas, condition, config, client)
        return result, recorder.payloads[0]

    def test_same_records_and_order_in_every_variant_with_packing_binding(self):
        for condition in ('C2', 'C2_pending_active'):
            (_, _, (base,), _, _), payload = self.ask(self.action, 'baseline', condition)
            original = json.loads(payload['messages'][1]['content'])['memory']
            self.assertEqual(original, base.text)
            if condition == 'C2':
                self.assertGreater(base.dropped_records, 0)
            else:
                self.assertGreater(base.evicted_records, 0)
            for variant in ('status', 'status_hint'):
                (_, _, (view,), _, _), payload = self.ask(self.action, variant, condition)
                self.assertEqual(view.retained_ids, base.retained_ids)
                shown = [json.loads(b) for b in json.loads(payload['messages'][1]['content'])['memory'].split('\n\n')]
                self.assertEqual([r['id'] for r in shown], base.retained_ids)
                self.assertTrue(all(r.pop('time_status') for r in shown))
                self.assertEqual('\n\n'.join(json.dumps(r, ensure_ascii=False) for r in shown), original)

    def test_the_baseline_request_is_exactly_the_original_request(self):
        (decision, *_), payload = self.ask(self.action, 'baseline', 'C2')
        view = self.canvas.retrieve(self.action.text, QueryPlan('current', None, self.action.text), 'C2', NOW)
        self.assertEqual(decision, 'clarify_location')
        self.assertEqual(payload['tools'], ACTION_TOOLS)
        self.assertEqual(payload['messages'], [
            {'role': 'system', 'content': ACTION_PROMPT},
            {'role': 'user', 'content': json.dumps({
                'question': self.action.text, 'question_date': NOW,
                'query_plan': {'mode': 'current', 'as_of': None, 'terms': self.action.text},
                'memory': view.text}, ensure_ascii=False)}])

    def test_text_probes_are_unchanged_by_the_status_variants(self):
        _, baseline = self.ask(self.text, 'baseline', 'C2')
        for variant in ('status', 'status_hint'):
            self.assertEqual(self.ask(self.text, variant, 'C2')[1], baseline)

    def test_the_runner_refuses_a_text_variant_on_action_probes(self):
        data = Path(self.tmp.name) / 'data.jsonl'
        write_histories([self.history], data, {})
        config = load_config(ROOT / 'configs/freshness/baseline.toml')
        config['experiment']['reader_variant'] = 'confirm'
        recorder = Recorder()
        cache = Cache(Path(self.tmp.name) / 'refused.sqlite')
        self.addCleanup(cache.db.close)
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, 'text probes only'):
            run(config, data, Path(self.tmp.name) / 'refused', client=Client(cache, TokenCounter(), transport=recorder))
        self.assertEqual(recorder.payloads, [])


if __name__ == '__main__':
    unittest.main()
