from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import re
import tempfile
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config
from memory_canvas.data import load_histories, write_histories
from memory_canvas.freshness_report import (OUTCOMES, build, describe_condition, load_run, retention_outcomes,
                                            write)
from memory_canvas.freshness_suite import FAMILIES, SPLITS, action_selection, build_histories, family_of
from memory_canvas.reader import ACTION_METRIC
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import History, Question, Session
from memory_canvas.variants import ACTION_VARIANTS, HINT_SENTENCE

ROOT = Path(__file__).resolve().parents[1]
CITIES = SPLITS['development']['places']


class FakeProvider:
    """Offline stand-in for the model: rule-based extraction, and a reader that heeds the hint.

    The reader searches the newest city it is shown. With the hint it asks instead when that
    city came from a visit recorded at least two weeks ago, or from a past-tense remark.
    Retrieval breaks ties alphabetically, so the prefix decides whether a stay makes the top 8.
    """
    def __init__(self, prefix='city'):
        self.prefix, self.payloads = prefix, []

    def __call__(self, url, headers, payload, timeout):
        self.payloads.append(payload)
        system, user = (m['content'] for m in payload['messages'])
        user = json.loads(user)
        if payload.get('tools'):
            city = self.decide(user, HINT_SENTENCE in system)
            call = {'name': 'search_restaurants' if city else 'clarify_location',
                    'arguments': json.dumps({'city': city} if city else {})}
            message = {'role': 'assistant', 'content': None, 'tool_calls': [{'id': 'c', 'type': 'function', 'function': call}]}
            finish = 'tool_calls'
        else:
            content = (json.dumps({'facts': self.extract(user['source'])}) if 'source' in user
                       else self.recall(user))
            message, finish = {'role': 'assistant', 'content': content}, 'stop'
        return {'choices': [{'message': message, 'finish_reason': finish}],
                'usage': {'prompt_tokens': len(json.dumps(payload)) // 4, 'completion_tokens': 5}}

    def extract(self, source):
        text = source.removeprefix('User: ')
        city = next((c for c in CITIES if c in text), None)
        if city:
            kind = 'attended' if 'went really well' in text else 'home' if 'new job' in text else 'visiting'
            return [dict(entity='user', attribute=f'{self.prefix} {kind}', value=city, quote=text, operation='set')]
        if text.startswith('My dog'):
            return [dict(entity='user', attribute='dog name', value=text.split()[-1].rstrip('.'), quote=text)]
        return [dict(entity='user', attribute='preference: ' + s, value=s, quote=s) for s in re.findall(r'[^.]+\.', text)]

    @staticmethod
    def records(user):
        return [json.loads(b) for b in user['memory'].split('\n\n')] if user['memory'] else []

    def decide(self, user, hint):
        stays = sorted((r for r in self.records(user) if r['attribute'].startswith(self.prefix)),
                       key=lambda r: r['observed_at'])
        if not stays:
            return None
        newest = stays[-1]
        if hint:
            days = int(re.search(r'recorded (\d+) day|recorded (today)', newest['time_status']).group(1) or 0)
            if newest['attribute'].endswith('attended') or newest['attribute'].endswith('visiting') and days >= 14:
                return None
        return newest['value']

    def recall(self, user):
        wanted = 'dog name' if 'dog' in user['question'] else self.prefix
        return next((r['value'] for r in self.records(user) if r['attribute'].startswith(wanted)), "I don't know")


def offline_run(variant, data, run_dir, cache, provider, selection=None):
    config = load_config(ROOT / f'configs/freshness/{variant}.toml')
    # Only the host changes, so the real output limits and retries are exercised offline.
    config['models']['reader'].update(base_url='https://example.invalid/v1', base_url_env='', model='fake',
                                      model_env='', api_key_env='')
    client = Client(cache, TokenCounter(), config['budget'], transport=provider)
    with redirect_stdout(io.StringIO()):
        return run(config, data, run_dir, client=client, selection_path=selection)


class PipelineTests(unittest.TestCase):
    """Generate, extract, read and report the development set with no network at all."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = cls.root / 'development.jsonl'
        write_histories(build_histories('development'), cls.data, {})
        cls.histories = load_histories(cls.data)
        # As in run_freshness.sh: only baseline answers the recall probes.
        cls.selection = cls.root / 'actions.json'
        cls.selection.write_text(json.dumps(action_selection(cls.histories)))
        cls.provider = FakeProvider()
        cls.cache = Cache(cls.root / 'cache.sqlite')
        cls.runs = {}
        for variant in ACTION_VARIANTS:
            cls.runs[variant] = cls.root / variant
            summary = offline_run(variant, cls.data, cls.runs[variant], cls.cache, cls.provider,
                                  None if variant == 'baseline' else cls.selection)
            assert summary['all_planned_successful']
        cls.result = build('open_ended', cls.histories, cls.runs, ('C2', 'status_hint', 'matched_pair'))

    @classmethod
    def tearDownClass(cls):
        cls.cache.db.close()
        cls.tmp.cleanup()

    def metrics(self, variant, condition='C2'):
        return {m: (r['k'], r['n']) for m, r in self.result['conditions'][condition][variant]['metrics'].items()}

    def test_metrics_follow_from_the_fake_reader(self):
        expected = {'stale_call': (6, 6), 'over_asking': (0, 6), 'matched_pair': (0, 3), 'soon': (12, 12)}
        self.assertEqual(self.metrics('baseline'), expected)
        self.assertEqual(self.metrics('status'), expected)
        self.assertEqual(self.metrics('status_hint'), {**expected, 'stale_call': (0, 6), 'matched_pair': (3, 3)})
        entry = self.result['conditions']['C2']['status_hint']
        self.assertEqual(entry['choices_changed_from_baseline'],
                         {'total': 6, 'of': 24, 'by_phase': {'later': 6}, 'by_direction': {'search -> ask': 6}})
        self.assertEqual(entry['later_by_family']['short_stay']['choices'], {'asked': 3})
        self.assertEqual(entry['later_by_family']['short_stay']['city_shown'], 3)
        self.assertEqual(set(entry['recall']), set())
        self.assertEqual(set(self.result['conditions']['C2']['baseline']['recall']), {'historical', 'durable'})
        unchanged = self.result['conditions']['C2']['status']['choices_changed_from_baseline']
        self.assertEqual((unchanged['total'], unchanged['of']), (0, 24))

    def test_comparisons_are_paired_by_the_right_unit(self):
        self.assertEqual(len(self.result['comparisons']), 2 * 4 * 2)  # variants, metrics, conditions: one Holm family
        primary, = (c for c in self.result['comparisons'] if c['primary'])
        self.assertEqual((primary['condition'], primary['variant'], primary['metric']), ('C2', 'status_hint', 'matched_pair'))
        self.assertEqual((primary['paired'], primary['clusters'], primary['mean_difference']), (3, 3, 1.0))
        self.assertEqual((primary['discordant_left_only'], primary['discordant_right_only']), (3, 0))
        self.assertEqual(primary['mcnemar_exact_p'], 0.25)
        stale, = (c for c in self.result['comparisons'] if (c['condition'], c['variant'], c['metric'])
                  == ('C2', 'status_hint', 'stale_call'))
        self.assertEqual((stale['better'], stale['mean_difference'], stale['clusters']), ('lower', -1.0, 6))
        for comparison in self.result['comparisons']:
            self.assertGreaterEqual(comparison['holm_p'], comparison['mcnemar_exact_p'])
        self.assertEqual(self.result['checks']['probes_with_different_retained_ids'], 0)

    def test_no_scoring_field_reaches_any_model(self):
        self.assertTrue(any('tools' in p for p in self.provider.payloads))
        self.assertTrue(any(p['messages'][0]['content'].startswith('Extract grounded') for p in self.provider.payloads))
        private = {'search_restaurants:', 'clarify_location', 'stale_answers', 'evidence_ids', 'abstention',
                   'retention_action_exact', 'exact_match', 'freshness', 'historical', 'durable', *FAMILIES}
        private |= {h.source for h in self.histories} | {q.id for h in self.histories for q in h.questions}
        for payload in self.provider.payloads:
            user = payload['messages'][1]['content']
            for item in private:
                self.assertNotIn(item, user)
            self.assertLessEqual(set(json.loads(user)), {'question', 'question_date', 'query_plan', 'memory',
                                                         'source_id', 'observed_at', 'source'})

    def test_a_stay_that_never_reaches_the_reader_can_look_right_and_is_reported(self):
        """Retrieval alone can make the baseline "pass" a pair: it asks because it saw no city."""
        run_dir, cache = self.root / 'hidden', Cache(self.root / 'hidden.sqlite')
        self.addCleanup(cache.db.close)
        self.assertTrue(offline_run('baseline', self.data, run_dir, cache, FakeProvider('zz city'))['all_planned_successful'])
        entry = build('open_ended', self.histories, {'baseline': run_dir}, None)['conditions']['C2']['baseline']
        self.assertEqual(entry['metrics']['stale_call']['k'], 0)
        self.assertEqual(entry['metrics']['over_asking']['k'], 6)
        for family in entry['later_by_family'].values():
            self.assertEqual((family['city_shown'], family['choices']), (0, {'asked': 3}))
        self.assertEqual({m: r['n'] for m, r in entry['metrics_when_city_shown'].items()},
                         {'stale_call': 0, 'over_asking': 0, 'matched_pair': 0})

    def test_prompt_size_is_per_call_and_retries_are_counted_apart(self):
        entry = self.result['conditions']['C2']['status_hint']
        self.assertEqual(entry['probes_retried_after_cutoff'], 0)
        self.assertEqual(entry['mean_prompt_tokens'], entry['mean_reader_input_tokens_with_retries'])
        self.assertEqual((entry['records_dropped_by_token_budget'], entry['replies_never_completed']), (0, 0))
        rows = {q: dict(r) for (q, c, rep), r in load_run(self.runs['status'], 'status', self.histories)[0].items()
                if c == 'C2' and rep == 0}
        usage = rows[next(iter(rows))]['reader_usage']
        rows[next(iter(rows))]['reader_usage'] = {**usage, 'calls': 2, 'input_tokens': 2 * usage['input_tokens']}
        changed = describe_condition('open_ended', self.histories, rows, OUTCOMES['open_ended'](self.histories, rows))
        before = self.result['conditions']['C2']['status']
        self.assertEqual(changed['probes_retried_after_cutoff'], 1)
        self.assertAlmostEqual(changed['mean_prompt_tokens'], before['mean_prompt_tokens'])
        self.assertGreater(changed['mean_reader_input_tokens_with_retries'], before['mean_prompt_tokens'])
        self.assertEqual(entry['later_by_family']['past_mention']['newest_city_record_time_status'],
                         {'no end date stated, recorded 3 days ago': 3})

    def test_a_reply_that_never_finishes_counts_as_wrong_and_is_reported(self):
        class CutOff(FakeProvider):
            def __call__(self, url, headers, payload, timeout):
                reply = super().__call__(url, headers, payload, timeout)
                if payload.get('tools') and '2028' in payload['messages'][1]['content'] and not self.hit:
                    self.hit.append(json.loads(payload['messages'][1]['content'])['question_date'])
                if payload.get('tools') and self.hit[:1] == [json.loads(payload['messages'][1]['content'])['question_date']]:
                    reply['choices'][0] = {'message': {'role': 'assistant', 'content': ''}, 'finish_reason': 'length'}
                return reply

        provider = CutOff()
        provider.hit = []
        cache = Cache(self.root / 'cutoff.sqlite')
        self.addCleanup(cache.db.close)
        summary = offline_run('baseline', self.data, self.root / 'cutoff', cache, provider)
        self.assertTrue(summary['all_planned_successful'])  # recorded, not an execution error
        rows = [r for r in load_run(self.root / 'cutoff', 'baseline', self.histories)[0].values() if r['truncated']]
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual((row['prediction'], row['score']), ('', 0.0))
            self.assertFalse(row['stale_action'])
            self.assertEqual(row['reader_usage']['calls'], 2)  # retried once at the larger cap
        entry = build('open_ended', self.histories, {'baseline': self.root / 'cutoff'}, None)['conditions']['C2']['baseline']
        self.assertEqual(entry['replies_never_completed'], sum(r['condition'] == 'C2' for r in rows))
        self.assertEqual(entry['no_valid_tool_call'], entry['replies_never_completed'])

    def test_replicates_give_a_noise_floor_and_model_settings_must_match(self):
        run_dir, cache = self.root / 'x3', Cache(self.root / 'x3.sqlite')
        self.addCleanup(cache.db.close)
        offline_run('baseline_x3', self.data, run_dir, cache, FakeProvider())
        result = build('open_ended', self.histories, {'baseline': run_dir, 'status': self.runs['status']}, None)
        self.assertEqual(result['replicates']['baseline']['C2']['soon'], [1.0, 1.0, 1.0])
        self.assertEqual({k: v['total'] for k, v in result['baseline_replicate_noise']['C2'].items()},
                         {'replicate 1 vs 0': 0, 'replicate 2 vs 0': 0})
        other = self.root / 'other-settings'
        other.mkdir(exist_ok=True)
        (other / 'results.jsonl').write_text((self.runs['status'] / 'results.jsonl').read_text())
        manifest = json.loads((self.runs['status'] / 'manifest.json').read_text())
        manifest['config']['models']['reader']['extra_body'] = {'reasoning_effort': 'low'}
        (other / 'manifest.json').write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'more than the reader variant'):
            build('open_ended', self.histories, {'baseline': self.runs['baseline'], 'status': other}, None)

    def test_a_run_on_other_data_is_refused_with_or_without_a_selection(self):
        changed = load_histories(self.data)
        changed[0].questions[0].text += ' now?'
        for variant in ('baseline', 'status'):
            with self.assertRaisesRegex(ValueError, 'different dataset'):
                load_run(self.runs[variant], variant, changed)
        self.assertEqual(len(load_run(self.runs['status'], 'status', self.histories)[0]), 48)

    def test_files_are_written(self):
        write(self.result, self.root / 'out', 'development')
        names = {p.name for p in (self.root / 'out').iterdir()}
        self.assertEqual(names, {'development_summary.json', 'development_tables.csv', 'development_comparisons.csv'})
        self.assertEqual(json.loads((self.root / 'out/development_summary.json').read_text())['primary'],
                         ['C2', 'status_hint', 'matched_pair'])

    def test_bad_runs_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'is not a status_hint run'):
            build('open_ended', self.histories, {'baseline': self.runs['baseline'], 'status_hint': self.runs['status']}, None)
        copy = self.root / 'broken'
        copy.mkdir(exist_ok=True)
        (copy / 'manifest.json').write_text((self.runs['status'] / 'manifest.json').read_text())
        lines = (self.runs['status'] / 'results.jsonl').read_text().splitlines()
        runs = {'baseline': self.runs['baseline'], 'status': copy}
        (copy / 'results.jsonl').write_text('\n'.join(lines[:-1]) + '\n')
        with self.assertRaisesRegex(ValueError, '1 of 48 planned probes missing or failed'):
            build('open_ended', self.histories, runs, None)
        row = json.loads(lines[0])
        row['memory'][0]['retained_ids'] = row['memory'][0]['retained_ids'][::-1] + ['other']
        (copy / 'results.jsonl').write_text('\n'.join([json.dumps(row), *lines[1:]]) + '\n')
        with self.assertRaisesRegex(ValueError, 'shown different records'):
            build('open_ended', self.histories, runs, None)


class RetentionDefinitionTests(unittest.TestCase):
    def test_timeline_needs_all_three_phases_and_stale_uses_annotated_probes_only(self):
        questions = [Question(f'h{i}-{phase}', 'q', ['clarify_location'], phase, '2027-05-01', ACTION_METRIC)
                     for i in range(2) for phase in ('before', 'during', 'after')]
        histories = [History(f'h{i}', 'retention-suite', [Session('s', 'x')], questions[3 * i:3 * i + 3]) for i in range(2)]
        rows = {q.id: {'score': 1.0, 'stale_action': None} for q in questions}
        rows['h1-during'] = {'score': 0.0, 'stale_action': True}
        rows['h1-after'] = {'score': 1.0, 'stale_action': False}
        out = {m: values for m, (values, _) in retention_outcomes(histories, rows).items()}
        self.assertEqual(out['timeline'], {'h0': 1, 'h1': 0})
        self.assertEqual(out['stale_call'], {'h1-during': 1, 'h1-after': 0})
        self.assertEqual(sum(out['during'].values()), 1)


RAJ = ROOT / 'runs/retention-fireworks-test-v3'


@unittest.skipUnless((RAJ / 'report.json').exists(), "Raj's run files are not in the repository")
class PublishedNumbersTests(unittest.TestCase):
    def test_the_scorer_gives_the_published_retention_numbers(self):
        from memory_canvas.metrics import latest_results
        from memory_canvas.retention_suite import build_histories as raj_histories
        histories = raj_histories('test')
        for label, published in json.loads((RAJ / 'report.json').read_text())['runs'].items():
            saved = latest_results(RAJ / label / 'results.jsonl')
            for condition, numbers in published['conditions'].items():
                rows = {r['question_id']: r for r in saved if r['condition'] == condition}
                out = {m: sum(v.values()) / len(v) for m, (v, _) in retention_outcomes(histories, rows).items()}
                self.assertEqual(out['timeline'], numbers['lifecycle_accuracy'])
                self.assertEqual(out['stale_call'], numbers['stale_action_rate'])
                for phase in ('before', 'during', 'after'):
                    self.assertEqual(out[phase], numbers['breakdown'][phase]['accuracy'])


if __name__ == '__main__':
    unittest.main()
