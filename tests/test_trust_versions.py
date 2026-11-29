from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config
from memory_canvas.memory import FactCanvas
from memory_canvas.reader import ACTION_METRIC, ACTION_PROMPT, ACTION_TOOLS, READER_PROMPT, answer
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import Fact, History, QueryPlan, Question, Session, timestamp
from memory_canvas.variants import (ACTION_VARIANTS, ACTION_VERSIONS, HINT_NO_TOOL_SENTENCE, HINT_ONLY_SENTENCE,
                                    HINT_SENTENCE, PHASE2_VARIANTS, STATUS_PLAIN_SENTENCE, STATUS_SENTENCE,
                                    action_prompt, system_prompt)

ROOT = Path(__file__).resolve().parents[1]
NOW = '2031-05-20T00:00:00+00:00'


class Recorder:
    def __init__(self):
        self.payloads = []

    def __call__(self, url, headers, payload, timeout):
        self.payloads.append(payload)
        call = {'id': 'c', 'type': 'function', 'function': {'name': 'clarify_location', 'arguments': '{}'}}
        return {'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [call]},
                             'finish_reason': 'tool_calls'}], 'usage': {'prompt_tokens': 10, 'completion_tokens': 2}}


class WordingTests(unittest.TestCase):
    def test_phase_2_wording_is_byte_for_byte_the_frozen_wording(self):
        frozen = json.loads((ROOT / 'results/freshness/frozen.json').read_text())['wording']
        self.assertEqual(STATUS_SENTENCE, frozen['status'])
        self.assertEqual(HINT_SENTENCE, frozen['status_hint_adds'])
        self.assertIs(action_prompt(ACTION_PROMPT, 'baseline'), ACTION_PROMPT)
        self.assertEqual(action_prompt(ACTION_PROMPT, 'status'), ACTION_PROMPT + frozen['status'])
        self.assertEqual(action_prompt(ACTION_PROMPT, 'status_hint'),
                         ACTION_PROMPT + frozen['status'] + frozen['status_hint_adds'])

    def test_new_wording_only_removes_parts_of_it(self):
        self.assertEqual(STATUS_PLAIN_SENTENCE, STATUS_SENTENCE.replace(' and is reliable', ''))
        self.assertEqual(HINT_NO_TOOL_SENTENCE, HINT_SENTENCE.replace(', and use clarify_location if it likely does not', ''))
        # The one allowed rewording: the hint names the record's date instead of the label.
        self.assertEqual(HINT_ONLY_SENTENCE.strip(), HINT_SENTENCE.strip().replace(
            'after that long', 'this long after its observed_at date'))
        self.assertNotIn('time_status', HINT_ONLY_SENTENCE)
        self.assertEqual({v: (s.label, s.keep_applicable) for v, s in ACTION_VERSIONS.items()}, {
            'baseline': (False, True), 'status': (True, True), 'status_plain': (True, True),
            'status_no_applicable': (True, False), 'hint_only': (False, True), 'status_hint': (True, True),
            'status_hint_notool': (True, True)})
        self.assertEqual(ACTION_VERSIONS['status_no_applicable'].sentences, STATUS_SENTENCE)
        self.assertEqual(PHASE2_VARIANTS, ('baseline', 'status', 'status_hint'))

    def test_text_probes_never_change(self):
        for version in ACTION_VARIANTS:
            self.assertIs(system_prompt(READER_PROMPT, version), READER_PROMPT)

    def test_configs_are_the_phase_2_top_32_settings_plus_the_version(self):
        top32 = load_config(ROOT / 'configs/freshness/top32_baseline.toml')
        self.assertEqual((top32['experiment']['conditions'], top32['experiment']['top_k']), (['C2'], 32))
        top32['experiment'].pop('reader_variant')
        for version in ACTION_VARIANTS:
            config = load_config(ROOT / f'configs/trust_curve/{version}.toml')
            self.assertEqual(config['experiment'].pop('reader_variant'), version)
            self.assertEqual(config, top32)
        for version in PHASE2_VARIANTS:
            config, single = (load_config(ROOT / f'configs/trust_curve/{version}{x}.toml') for x in ('_x3', ''))
            self.assertEqual((config['experiment'].pop('replicates'), single['experiment'].pop('replicates')), (3, 1))
            self.assertEqual(config, single)


class RequestTests(unittest.TestCase):
    """What each version sends differs from baseline only by its permitted change."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        facts = [Fact(f'f{i:02}', 'user', f'detail {i:02}', 'Waco ' * 10, f's{i}', 'quote', i, '', 'set',
                      timestamp(f'2031-05-{1 + i:02}'), None if i % 2 else timestamp('2031-05-10'),
                      None if i % 2 else timestamp('2031-05-25')) for i in range(12)]
        self.question = Question('a', 'Any good ramen nearby?', ['clarify_location'], 'd21', NOW, ACTION_METRIC)
        history = History('h', 'test', [Session('s0', 'text', timestamp('2031-05-01'))], [self.question])
        self.canvas = FactCanvas(history, facts, TokenCounter(), memory_tokens=700, top_k=32)

    def send(self, version):
        config = load_config(ROOT / f'configs/trust_curve/{version}.toml')
        config['models']['reader'] = {'base_url': 'https://example.invalid/v1', 'model': 'fake', 'api_key_env': ''}
        # A fresh cache each time, so every request is really built and recorded.
        recorder, cache = Recorder(), Cache(Path(tempfile.mkdtemp(dir=self.tmp.name)) / 'cache.sqlite')
        self.addCleanup(cache.db.close)
        _, _, (view,), _, _ = answer(self.question, QueryPlan('current', None, self.question.text), self.canvas, 'C2',
                                     config, Client(cache, TokenCounter(), transport=recorder))
        payload, = recorder.payloads
        return view, payload

    def test_every_version_changes_only_what_it_may(self):
        base_view, base = self.send('baseline')
        base_user = json.loads(base['messages'][1]['content'])
        self.assertEqual(base['messages'][0]['content'], ACTION_PROMPT)
        self.assertEqual(base_user['memory'], base_view.text)
        self.assertGreater(base_view.dropped_records, 0)  # packing is binding, so order could matter
        base_records = [json.loads(b) for b in base_user['memory'].split('\n\n')]
        self.assertEqual({r['status'] for r in base_records}, {'applicable'})
        for version, spec in ACTION_VERSIONS.items():
            with self.subTest(version=version):
                view, payload = self.send(version)
                user = json.loads(payload['messages'][1]['content'])
                self.assertEqual(view.retained_ids, base_view.retained_ids)
                self.assertEqual(payload['messages'][0]['content'], ACTION_PROMPT + spec.sentences)
                self.assertEqual(payload['tools'], ACTION_TOOLS)
                self.assertEqual({k: v for k, v in payload.items() if k != 'messages'},
                                 {k: v for k, v in base.items() if k != 'messages'})
                self.assertEqual({k: v for k, v in user.items() if k != 'memory'},
                                 {k: v for k, v in base_user.items() if k != 'memory'})
                records = [json.loads(b) for b in user['memory'].split('\n\n')]
                for record, original in zip(records, base_records, strict=True):
                    expected = dict(original)
                    if spec.label:
                        self.assertTrue(record.pop('time_status'))
                    if not spec.keep_applicable:
                        expected.pop('status')
                    self.assertEqual(record, expected)  # time_status sits after valid_to; nothing else moves
                    self.assertEqual(list(record), list(expected))
                if not spec.label and spec.keep_applicable:
                    self.assertEqual(user['memory'], base_user['memory'])


if __name__ == '__main__':
    unittest.main()
