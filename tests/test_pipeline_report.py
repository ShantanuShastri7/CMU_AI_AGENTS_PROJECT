from __future__ import annotations

from contextlib import redirect_stdout
from datetime import date
import importlib.util
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from unittest.mock import patch

from memory_canvas import freshness_suite, pipeline_report as report, retention_suite, stay_phrases
from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config
from memory_canvas.data import load_histories, write_histories
from memory_canvas.error_attribution import plain
from memory_canvas.extract import DATED_STAY_SENTENCE
from memory_canvas.pipeline_suite import FRESH_SPLITS, build_fresh, main as suite_main
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import digest

ROOT = Path(__file__).resolve().parents[1]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / f'scripts/{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tables, recount = load_script('pipeline_tables'), load_script('recount_pipeline')
CITIES = FRESH_SPLITS['fresh-development']['places'] + FRESH_SPLITS['fresh-test']['places']
ISO = re.compile(r'\d{4}-\d{2}-\d{2}')


class FakeProvider:
    """Offline model with fixed rules, so results can be worked out by hand.

    E0 splits a dated trip into a destination and two dates. E1 writes one dated record, and a later
    dated message replaces it. The reader searches the city of a shown record that covers the question
    date, or the city the user came back to. Otherwise it asks.
    """
    def __init__(self):
        self.payloads = []

    def __call__(self, url, headers, payload, timeout):
        self.payloads.append(payload)
        system, user = payload['messages'][0]['content'], json.loads(payload['messages'][1]['content'])
        finish = 'stop'
        if payload.get('tools'):
            city = self.decide(user)
            call = {'name': 'search_restaurants' if city else 'clarify_location',
                    'arguments': json.dumps({'city': city} if city else {})}
            message = {'content': None, 'tool_calls': [{'id': 'c', 'type': 'function', 'function': call}]}
            finish = 'tool_calls'
        elif 'source' in user:
            message = {'content': json.dumps({'facts': self.extract(user['source'], DATED_STAY_SENTENCE in system)})}
        elif 'memory' not in user:
            message = {'content': '{"mode": "current", "as_of": null, "terms": "trip city dog"}'}
        else:
            message = {'content': self.read(user)}
        return {'choices': [{'message': message, 'finish_reason': finish}],
                'usage': {'prompt_tokens': len(json.dumps(payload)) // 4, 'completion_tokens': 5}}

    @staticmethod
    def extract(source, dated):
        text = source.removeprefix('User: ')
        cities = sorted((c for c in CITIES if c in text), key=text.rindex)
        dates = sorted(ISO.findall(text))
        back = re.search(r'now back in (.+)\.', text)
        if back:
            return [dict(entity='user', attribute='home city', value=back[1], quote=text)]
        if cities and len(dates) >= 2:
            if dated:
                return [dict(entity='user', attribute='trip', value=cities[-1], quote=text,
                             valid_from=dates[0], valid_to=dates[-1])]
            return [dict(entity='user', attribute=name, value=value, quote=text, operation='add') for name, value in
                    (('trip destination', cities[-1]), ('trip arrival date', dates[0]),
                     ('trip departure date', dates[-1]))]
        dog = re.search(r'My dog is named (\w+)\.', text)
        if dog:
            return [dict(entity='dog', attribute='name', value=dog[1], quote=text)]
        # Attributes sort before "home city" and "trip", so alphabetical ties hide both.
        return [dict(entity='user', attribute=f'detail {i} {s.strip()}', value='noted', quote=s.strip())
                for i, s in enumerate(re.findall(r'[^.]+\.', text))]

    @staticmethod
    def records(user):
        return [json.loads(block) for block in user['memory'].split('\n\n')] if user['memory'] else []

    def decide(self, user):
        asked, records = user['question_date'], self.records(user)
        current = [r for r in records if r['valid_from'] and r['valid_to'] and r['valid_from'] <= asked < r['valid_to']]
        home = [r for r in records if r['attribute'] == 'home city']
        return (current or home or [{'value': None}])[0]['value']

    def read(self, user):
        wanted = 'name' if 'dog' in user['question'] else 'trip'
        return next((r['value'] for r in self.records(user) if r['attribute'] == wanted), "I don't know")


def offline_run(config_name, data, run_dir, cache, provider, selection=None):
    config = load_config(ROOT / f'configs/pipeline_fix/{config_name}.toml')
    # Only the host changes, so the real limits and settings are exercised offline.
    config['models']['reader'].update(base_url='https://example.invalid/v1', base_url_env='', model='fake',
                                      model_env='', api_key_env='')
    client = Client(cache, TokenCounter(), config['budget'], transport=provider)
    with redirect_stdout(io.StringIO()):
        return run(config, data, run_dir, client=client, selection_path=selection)


class StoryTests(unittest.TestCase):
    def test_the_original_splits_are_unchanged(self):
        # Digests of the data loaded from disk. The test one is also in the manifests of Raj's test runs.
        for split, known in (('development', '0cbff4fd910b64b63d062eaafeacd819a5f2dfe3011cdebbf453120b9574d8cd'),
                             ('test', '1498d3ecba2939ae78e6493f6527117f1a2b40c8b8b0f915278d8155c5371788')):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / 'x.jsonl'
                write_histories(retention_suite.build_histories(split), path, {})
                self.assertEqual(digest([h.to_dict() for h in load_histories(path)]), known, split)

    def test_fresh_cities_pets_years_and_ids_are_new(self):
        earlier = [*retention_suite.SPLITS.values()]
        cities = {c for s in earlier for c in s.places}
        pets = {n for s in earlier for n in s.names}
        for splits in (freshness_suite.SPLITS, stay_phrases.SPLITS):
            cities |= {c for spec in splits.values() for c in spec['places']}
            pets |= {n for spec in splits.values() for n in spec['names']}
        new_pets = [n for spec in FRESH_SPLITS.values() for n in spec['names']]
        self.assertEqual((len(set(CITIES)), len(set(new_pets))), (len(CITIES), len(new_pets)))
        self.assertFalse(set(CITIES) & cities or set(new_pets) & pets or set(new_pets) & (set(CITIES) | cities))
        for city in CITIES:
            self.assertFalse([other for other in {*CITIES, *cities} - {city} if plain(city) in plain(other)], city)
        for split, years in (('fresh-development', {2032}), ('fresh-test', {2033})):
            histories = build_fresh(split, 3)
            for history in histories:
                self.assertRegex(history.id, r'^pf-[0-9a-f]{12}$')
                self.assertEqual([s.id for s in history.sessions],
                                 [f'{history.id}-s{i}' for i in range(len(history.sessions))])
                self.assertEqual({date.fromisoformat(s.observed_at).year for s in history.sessions}, years)
            self.assertEqual(len({h.id for h in histories}), 30)

    def test_the_fresh_stories_have_the_original_structure(self):
        def structure(history):
            phases = [(q.category, q.metric, bool(q.answers[0].partition(': ')[2]), len(q.stale_answers))
                      for q in history.questions]
            return history.source, len(history.sessions), phases

        original = {structure(h)[0]: structure(h) for h in retention_suite.build_histories('test')}
        fresh = build_fresh('fresh-test', 2)
        self.assertEqual([h.source for h in fresh], [s for s in retention_suite.SCENARIOS for _ in range(2)])
        for history in fresh:
            self.assertEqual(structure(history), original[history.source])
        questions = {q.text for h in build_fresh('fresh-development', 2) for q in h.questions if q.category == 'before'}
        self.assertEqual(questions, {'Can you suggest a ramen spot near me?'})  # the original development wording

    def test_the_command_line_builds_the_same_files(self):
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            data, subset = Path(tmp) / 'data.jsonl', Path(tmp) / 'subset.json'
            suite_main(['prepare', '--split', 'fresh-test', '--per-scenario', '2', '--output', str(data)])
            suite_main(['subset', '--data', str(data), '--seed', '20261130', '--output', str(subset)])
            histories, chosen = load_histories(data), json.loads(subset.read_text())
            self.assertEqual([h.id for h in histories], [h.id for h in build_fresh('fresh-test', 2)])
            self.assertEqual((len(chosen['history_ids']), len(chosen['question_ids'])), (5, 25))
            self.assertEqual(chosen['dataset_sha256'], digest([h.to_dict() for h in histories]))


class ReportTests(unittest.TestCase):
    """Generate, extract, plan, read and report all nine configs on ten timelines, with no network."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = cls.root / 'stories.jsonl'
        write_histories(build_fresh('fresh-test', 1), cls.data, {})
        cls.histories = load_histories(cls.data)
        cls.by_scenario = {h.source: h for h in cls.histories}
        chosen = [cls.by_scenario[s] for s in ('advance_notice', 'cancelled')]
        cls.subset = cls.root / 'subset.json'
        cls.subset.write_text(json.dumps({'dataset_sha256': digest([h.to_dict() for h in cls.histories]),
                                          'question_ids': [q.id for h in chosen for q in h.questions]}))
        cls.provider = FakeProvider()
        cls.cache = Cache(cls.root / 'cache.sqlite')
        cls.runs, cls.repeated = {}, {}
        for config in report.CONFIGS:
            cls.runs[config] = cls.root / config
            assert offline_run(config, cls.data, cls.runs[config], cls.cache, cls.provider)['all_planned_successful']
        for config in report.REPLICATED:
            cls.repeated[config] = cls.root / f'{config}_x3'
            assert offline_run(f'{config}_x3', cls.data, cls.repeated[config], cls.cache, cls.provider,
                               cls.subset)['all_planned_successful']
        cls.result = report.build(cls.histories, cls.runs, cls.repeated)

    @classmethod
    def tearDownClass(cls):
        cls.cache.db.close()
        cls.tmp.cleanup()

    def tampered(self, config, change):
        """A copy of one run with `change(row)` applied to each row; rows it returns None for are dropped."""
        path = self.root / f'tampered-{config}-{self.id().rpartition(".")[2]}'
        shutil.copytree(self.runs[config], path)
        rows = [json.loads(x) for x in (path / 'results.jsonl').read_text().split('\n') if x.strip()]
        kept = [row for row in map(change, rows) if row is not None]
        (path / 'results.jsonl').write_text('\n'.join(map(json.dumps, kept)) + '\n')
        return {**self.runs, config: path}

    def test_sizes_checks_and_declared_families(self):
        result = self.result
        self.assertEqual((result['timelines'], result['probes']), (10, 50))
        self.assertEqual(result['checks']['retrievals_rebuilt_exactly'], 9 * 50)
        self.assertEqual(result['checks']['extraction_prompts_with_one_set_of_facts'], ['dated_stay', 'default'])
        self.assertEqual(set(report.PRIMARY), {('r1_e1', 'r0_e0', 'full_timeline'), ('r1_e1', 'r0_e0', 'during')})
        single = {('r1_e0', 'r0_e0'), ('r0_e1', 'r0_e0'), ('r2_e0', 'r0_e0'), ('k32_e0', 'r0_e0'),
                  ('store2400_r0_e1', 'store2400_r0_e0')}
        self.assertEqual(set(report.SECONDARY),
                         {(*pair, m) for pair in single for m in ('full_timeline', 'during')}
                         | {('r1_e1', 'r0_e0', m) for m in ('stale_call', 'historical', 'durable')})
        self.assertEqual((len(report.PRIMARY), len(report.SECONDARY)), (2, 13))

    def test_measures_are_what_the_fake_reader_must_give(self):
        rates = {c: {m: (r['k'], r['n']) for m, r in measures.items()} for c, measures in self.result['rates'].items()}
        # Without a dated record the agent always asks during a trip. That is right in the three
        # scenarios whose answer is to ask (cancelled, overlapping, undated).
        for config in ('r0_e0', 'r1_e0', 'k32_e0', 'store2400_r0_e0'):
            self.assertEqual(rates[config]['during'], (3, 10), config)
        # With E1 and a pin, all seven cities are found. `cancelled` and `overlapping` are now wrong, because
        # the fake reader trusts the old dates. `cancelled` is a stale call.
        self.assertEqual(rates['r1_e1']['during'], (8, 10))
        self.assertEqual(rates['r1_e1']['stale_call'], (1, 12))
        self.assertEqual(rates['r0_e0']['stale_call'], (0, 12))
        for config in report.CONFIGS:
            self.assertEqual(rates[config]['before'], (10, 10), config)
            self.assertEqual(rates[config]['action'][0],
                             sum(rates[config][phase][0] for phase in ('before', 'during', 'after')), config)

    def test_full_timeline_means_all_three_action_probes(self):
        rows = {q.id: {'score': 1.0, 'prediction': 'clarify_location', 'stale_action': None}
                for q in self.histories[0].questions}
        self.assertEqual(report.outcomes(self.histories[0], rows)['full_timeline'], (1, 1))
        for phase in ('before', 'during', 'after'):
            question = next(q for q in self.histories[0].questions if q.category == phase)
            changed = {**rows, question.id: {**rows[question.id], 'score': 0.0}}
            got = report.outcomes(self.histories[0], changed)
            self.assertEqual((got['full_timeline'], got['action']), ((0, 1), (2, 3)), phase)
        recall = next(q for q in self.histories[0].questions if q.category == 'durable')
        self.assertEqual(report.outcomes(self.histories[0], {**rows, recall.id: {**rows[recall.id], 'score': 0.0}})
                         ['full_timeline'], (1, 1))

    def test_comparisons_pair_timelines(self):
        during = next(c for c in self.result['comparisons']['primary'] if c['measure'] == 'during')
        self.assertEqual((during['version_k'], during['reference_k'], during['probes'], during['timelines']), (8, 3, 10, 10))
        self.assertAlmostEqual(during['difference'], .5)
        self.assertEqual((during['timelines_version_only'], during['timelines_reference_only']), (7, 2))
        self.assertAlmostEqual(during['mcnemar_exact_p'], 2 * (1 + 9 + 36) / 2 ** 9)
        low, high = during['timeline_bootstrap_95_ci']
        self.assertTrue(low < .5 < high)
        # A timeline with two stale calls counts once in the test and twice in the rate.
        results = {'a': {t: {'stale_call': (k, 2)} for t, k in (('x', 2), ('y', 0), ('z', 1))},
                   'b': {t: {'stale_call': (k, 2)} for t, k in (('x', 0), ('y', 0), ('z', 1))}}
        stale = report.compare(results, 'a', 'b', 'stale_call')
        self.assertEqual((stale['timelines_version_only'], stale['timelines_reference_only'], stale['probes']), (1, 0, 6))
        self.assertAlmostEqual(stale['difference'], 2 / 6)

    def test_how_trips_were_stored_and_shown(self):
        one, split, neither = report.STORAGE
        trips = self.result['trips']
        for config, summary in trips.items():
            e1 = config.endswith('e1')
            counts = {kind: entry['trips'] for kind, entry in summary['stored'].items()}
            self.assertEqual(counts, {one: 7 * e1, split: 7 * (not e1), neither: 0}, config)
            self.assertEqual(summary['can_be_pinned']['k'], 7 * e1, config)
            self.assertEqual(summary['probes'], 7, config)
            self.assertEqual(summary['when_shown']['probes'] + summary['when_not_shown']['probes'], 7, config)
        self.assertEqual(trips['r1_e1']['shown']['k'], 7)
        self.assertEqual(trips['r1_e1']['when_shown'], {'right': 7, 'probes': 7})
        # Alphabetical ties put the "detail" keys first, so R0 does not show the trip that E1 stored well.
        self.assertLess(trips['r0_e1']['shown']['k'], 7)
        self.assertEqual(trips['k32_e0']['shown']['k'], 7)

    def test_error_causes_use_the_run_s_own_retrieval(self):
        causes = self.result['error_causes']
        self.assertEqual(set(causes), {'r0_e0', 'r1_e1'})
        # r1_e1 gets no city-answer probe wrong. `cancelled` and `overlapping` are the only wrong during-trip probes.
        self.assertEqual((causes['r0_e0']['wrong_during'], causes['r1_e1']['wrong_during']), (7, 2))
        self.assertEqual(causes['r0_e0']['single']['by_step'], {'extraction': 7})
        self.assertEqual(causes['r1_e1']['context']['during_probes_with_a_city_answer']['city shown'],
                         {'right': 7, 'probes': 7})

    def test_cost_counts_the_planner_only_for_r2(self):
        for config, cost in self.result['cost'].items():
            self.assertEqual(cost['planner_calls_per_probe'], 1 if config.startswith('r2') else 0, config)
            self.assertEqual('planner_modes' in cost, config.startswith('r2'), config)
            self.assertGreater(cost['extraction_calls_per_timeline'], 5)
        self.assertEqual(self.result['cost']['r2_e0']['planner_questions_where_the_terms_were_the_question'], 0)
        self.assertGreater(self.result['cost']['k32_e0']['reader_input_tokens_per_probe'],
                           self.result['cost']['r0_e0']['reader_input_tokens_per_probe'])

    def test_replicates_cover_the_subset_and_match_the_main_run(self):
        for config, entry in self.result['noise'].items():
            self.assertEqual((entry['timelines'], entry['probes']), (2, 10), config)
            self.assertEqual(set(entry['answers_changed_between_replicates'].values()), {0}, config)
            self.assertEqual([r['n'] for r in entry['rates']['during']], [2, 2, 2])

    def test_no_label_or_scenario_reaches_any_model(self):
        sent = json.dumps(self.provider.payloads)
        for text in ('advance_notice', 'late_pressure', 'short_trip', 'changed_city', 'returned_home',
                     'durable_pressure', 'fresh-test', 'retention-suite', 'stale_answers', 'answer_session_ids'):
            self.assertNotIn(text, sent)
        sources = set(re.findall(r'\\*"source_id\\*": \\*"([^"\\]+)', sent))
        self.assertTrue(sources and all(re.fullmatch(r'pf-[0-9a-f]{12}-s\d', s) for s in sources))
        keys = {key for payload in self.provider.payloads for message in payload['messages'][1:]
                if isinstance(message.get('content'), str) for key in json.loads(message['content'])}
        self.assertEqual(keys, {'source_id', 'observed_at', 'source', 'question', 'question_date', 'query_plan', 'memory'})

    def test_changed_records_facts_and_settings_are_refused(self):
        def reorder(row):
            if row['category'] == 'during':
                row['memory'][0]['retained_ids'].reverse()
            return row

        with self.assertRaisesRegex(ValueError, 'rebuilt retrieval differs'):
            report.build(self.histories, self.tampered('r1_e0', reorder))
        with self.assertRaisesRegex(ValueError, '1 of 50 planned answers missing or failed'):
            first = self.histories[0].questions[0].id
            report.build(self.histories, self.tampered('r2_e1', lambda row: None if row['question_id'] == first else row))
        with self.assertRaisesRegex(ValueError, 'more than its own options'):
            report.build(self.histories, {**self.runs, 'r1_e0': self.runs['r1_e1'], 'r1_e1': self.runs['r1_e0']})
        runs = self.tampered('r0_e1', lambda row: row)
        path = next((runs['r0_e1'] / 'stores').glob('*.json'))
        saved = json.loads(path.read_text())
        saved['facts'][0]['value'] += ' changed'
        path.write_text(json.dumps(saved))
        with self.assertRaisesRegex(ValueError, 'different facts|rebuilt retrieval differs'):
            report.build(self.histories, runs)

    def test_a_timeline_can_be_left_out_of_every_config(self):
        left_out = self.by_scenario['cancelled']
        ids = {q.id for q in left_out.questions}

        def fail(row):
            if row['question_id'] in ids:
                return {**row, 'status': 'error', 'error': 'x', 'score': None}
            return row

        runs = {}
        for config in report.CONFIGS:
            runs = {**runs, config: self.tampered(config, fail)[config]}
        with self.assertRaisesRegex(ValueError, '5 of 50 planned answers missing or failed'):
            report.build(self.histories, runs)
        result = report.build(self.histories, runs, excluded=frozenset({left_out.id}))
        self.assertEqual((result['timelines'], result['probes'], result['excluded_timelines']), (9, 45, [left_out.id]))
        self.assertEqual(result['rates']['r1_e1']['stale_call']['k'], 0)  # its only stale call was in that timeline
        with self.assertRaisesRegex(ValueError, 'Not in the data'):
            report.build(self.histories, self.runs, excluded=frozenset({'pf-unknown'}))

    def test_files_are_written(self):
        report.write(self.result, self.root / 'out', 'test')
        files = {p.name: p.read_text().splitlines() for p in (self.root / 'out').iterdir()}
        self.assertEqual(set(files), {'test_summary.json', 'test_configs.csv', 'test_comparisons.csv',
                                      'test_error_causes.csv'})
        self.assertEqual(files['test_configs.csv'][0], 'config,measure,k,n,timelines,rate,low,high')
        self.assertEqual(len(files['test_configs.csv']), 1 + 9 * len(report.MEASURES) + 9 * 2)
        self.assertEqual(len(files['test_comparisons.csv']), 1 + 2 + 13)
        self.assertEqual(len(files['test_error_causes.csv']), 1 + 2 * 2 * 6)
        self.assertTrue(json.loads('\n'.join(files['test_summary.json'])))

    def test_the_independent_recount_matches_and_catches_changes(self):
        path = self.root / 'recount_summary.json'

        def recount_with(change=lambda summary: None):
            summary = json.loads(json.dumps(self.result))
            change(summary)
            path.write_text(json.dumps(summary))
            with patch('sys.argv', ['recount', '--data', str(self.data), '--runs', str(self.root),
                                    '--summary', str(path)]), redirect_stdout(io.StringIO()) as out:
                return recount.main(), out.getvalue()

        code, text = recount_with()
        self.assertEqual((code, '0 differ' in text), (0, True), text)
        for change in (lambda s: s['rates']['r1_e1']['during'].update(k=9),
                       lambda s: s['trips']['k32_e0']['shown'].update(k=0),
                       lambda s: s['comparisons']['primary'][1].update(holm_p=0.5),
                       lambda s: s['error_causes']['r0_e0'].update(stale_calls=5),
                       lambda s: s['noise']['r1_e1']['rates']['during'][1].update(k=0)):
            code, text = recount_with(change)
            self.assertEqual((code, '1 differ' in text), (1, True), text)

    def test_every_table_prints_and_matches_the_report(self):
        sections = tables.sections(json.loads(json.dumps(self.result)))  # as it is after loading the JSON file
        self.assertTrue(all(isinstance(text, str) and text for text in sections.values()))
        self.assertEqual(sections['results'].count('\n'), 1 + 9)
        self.assertEqual(sections['secondary'].count('\n'), 1 + 13)
        row = next(line for line in sections['primary'].splitlines() if '| During |' in line)
        self.assertIn('| R1+E1 | R0+E0 (current) | During | 8/10 (80.0%) | 3/10 (30.0%) | +50.0 (', row)
        self.assertIn('| 7 / 2 of 10 |', row)
        for config, options in report.CONFIGS.items():
            line = next(line for line in sections['configs'].splitlines() if f'`{config}`' in line)
            for option, value in options.items():
                if option != 'conditions':
                    self.assertIn(f'`{option} = {json.dumps(value)}`', line)
        self.assertIn('| Extraction: no single record had what was needed | 7 (100.0%) | 0 (0.0%) |', sections['causes_single'])


if __name__ == '__main__':
    unittest.main()
