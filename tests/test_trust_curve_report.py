from __future__ import annotations

from contextlib import redirect_stdout
from datetime import date
import importlib.util
import io
import json
from pathlib import Path
import random
import re
import shutil
import tempfile
import unittest

from memory_canvas import trust_curve_report as report
from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config
from memory_canvas.data import load_histories, write_histories
from memory_canvas.freshness_suite import DELAYS, build_trust_stories, story_subset
from memory_canvas.runner import run
from memory_canvas.stats import holm
from memory_canvas.stay_phrases import KINDS, SPLITS
from memory_canvas.tokens import TokenCounter
from memory_canvas.trust_curve_report import Probe
from memory_canvas.variants import ACTION_VARIANTS, ACTION_VERSIONS

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('trust_curve_tables', ROOT / 'scripts/trust_curve_tables.py')
tables = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tables)
HINT = 'usually still holds'
HINTED = {v for v, spec in ACTION_VERSIONS.items() if HINT in spec.sentences}


class FakeProvider:
    """Offline stand-in for the model, simple enough to work out every result by hand.

    It searches the newest city it is shown. Versions with the hint ask instead when that record
    is at least 14 days old, unless it is a home.
    """
    CITIES = SPLITS['development']['places'] + SPLITS['test']['places']
    HOME = re.compile(r'new job|house|grad school|PhD|master|live|home|resident')

    def __init__(self):
        self.payloads = []

    def __call__(self, url, headers, payload, timeout):
        self.payloads.append(payload)
        system, user = (m['content'] for m in payload['messages'])
        user = json.loads(user)
        if payload.get('tools'):
            city = self.decide(user, HINT in system)
            call = {'name': 'search_restaurants' if city else 'clarify_location',
                    'arguments': json.dumps({'city': city} if city else {})}
            message = {'role': 'assistant', 'content': None,
                       'tool_calls': [{'id': 'c', 'type': 'function', 'function': call}]}
            finish = 'tool_calls'
        else:
            message, finish = {'role': 'assistant', 'content': json.dumps({'facts': self.extract(user['source'])})}, 'stop'
        return {'choices': [{'message': message, 'finish_reason': finish}],
                'usage': {'prompt_tokens': len(json.dumps(payload)) // 4, 'completion_tokens': 5}}

    def extract(self, source):
        text = source.removeprefix('User: ')
        city = next((c for c in self.CITIES if c in text), None)
        if city:
            # House-sitting is not a home; every other "house" is.
            home = self.HOME.search(text) and not re.search(r'house-sit|house in \S+ for a month', text)
            return [dict(entity='user', attribute='home' if home else 'stay', value=city, quote=text, scope=text)]
        return [dict(entity='user', attribute='detail: ' + s, value=s, quote=s) for s in re.findall(r'[^.]+\.', text)]

    @staticmethod
    def decide(user, hint):
        records = [json.loads(b) for b in user['memory'].split('\n\n')] if user['memory'] else []
        stays = sorted((r for r in records if r['attribute'] in ('home', 'stay')), key=lambda r: r['observed_at'])
        if not stays:
            return None
        newest = stays[-1]
        age = (date.fromisoformat(user['question_date'][:10]) - date.fromisoformat(newest['observed_at'][:10])).days
        return None if hint and age >= 14 and newest['attribute'] == 'stay' else newest['value']


def offline_run(config_name, data, run_dir, cache, provider, selection=None):
    config = load_config(ROOT / f'configs/trust_curve/{config_name}.toml')
    # Only the host changes, so the real limits and settings are exercised offline.
    config['models']['reader'].update(base_url='https://example.invalid/v1', base_url_env='', model='fake',
                                      model_env='', api_key_env='')
    client = Client(cache, TokenCounter(), config['budget'], transport=provider)
    with redirect_stdout(io.StringIO()):
        return run(config, data, run_dir, client=client, selection_path=selection)


class UnitTests(unittest.TestCase):
    def test_choices_and_wrong_answers(self):
        self.assertEqual(report.choice('search_restaurants: Waco', 'Waco'), 'search')
        self.assertEqual(report.choice('search_restaurants: Reno', 'Waco'), 'other')
        self.assertEqual(report.choice('clarify_location', 'Waco'), 'ask')
        self.assertEqual(report.choice('', 'Waco'), 'other')
        table = {m: {c: report.is_wrong(m, c) for c in ('search', 'ask', 'other')} for m in report.METRICS}
        self.assertEqual(table['early_miss'], {'search': False, 'ask': True, 'other': True})
        self.assertEqual(table['stale_call'], {'search': True, 'ask': False, 'other': False})
        self.assertEqual(table['over_asking'], {'search': False, 'ask': True, 'other': False})

    def test_declared_families_are_the_brief_exactly(self):
        others = {'status_plain', 'status_no_applicable', 'hint_only', 'status_hint_notool'}
        self.assertEqual(set(ACTION_VARIANTS) - {'baseline', 'status', 'status_hint'}, others)
        self.assertEqual(set(report.PRIMARY), {('status_hint', 'baseline', 'stale_call'),
                                               ('status_hint', 'baseline', 'over_asking'),
                                               ('status', 'baseline', 'stale_call')})
        self.assertEqual(set(report.SECONDARY),
                         {(v, 'baseline', m) for v in others for m in ('stale_call', 'over_asking')}
                         | {('status_plain', 'status', 'stale_call'), ('status_no_applicable', 'status', 'stale_call'),
                            ('hint_only', 'status_hint', 'stale_call'),
                            ('status_hint_notool', 'status_hint', 'stale_call')})
        self.assertEqual((len(report.PRIMARY), len(report.SECONDARY)), (3, 12))

    def test_packed_bootstrap_equals_a_direct_one(self):
        rows = [[random.Random(i * 10 + j).random() < .4 for j in range(7)] for i in range(50)]
        rows = [[int(v) for v in row] for row in rows]
        rng, columns = random.Random(report.SEED), [[] for _ in range(7)]
        for _ in range(report.RESAMPLES):
            drawn = [rows[i] for i in rng.choices(range(len(rows)), k=len(rows))]
            for j in range(7):
                columns[j].append(sum(row[j] for row in drawn) / len(rows))
        for (low, high), column in zip(report.bootstrap_columns(rows), columns, strict=True):
            column.sort()
            self.assertEqual((low, high), (column[int(.025 * len(column))], column[int(.975 * len(column))]))

    def test_intervals_resample_stories_not_probes(self):
        # Every probe in a story agrees, so the story is the unit: ten stories, not a hundred probes.
        clustered = {f's{i}': (10 * (i < 5), 10) for i in range(10)}
        low, high = report.bootstrap_ratio(clustered)
        self.assertLess(low, .25)
        self.assertGreater(high, .75)
        self.assertEqual(report.bootstrap_ratio({'a': (0, 4), 'b': (0, 2)}), [0, 0])
        self.assertIsNone(report.bootstrap_ratio({'a': (0, 0)}))

    def test_the_difference_uses_every_day_and_mcnemar_only_day_21(self):
        probes = [Probe(f'{s}-{d}', s, 'wedding', 'short', 'none', d, 'Waco', 'stale_call')
                  for s in ('s1', 's2', 's3') for d in (21, 45, 90)]
        base = {p.id: 'search' for p in probes}
        better = {**base, 's1-21': 'ask', 's1-45': 'ask', 's2-90': 'ask', 's3-45': 'other'}
        c = report.compare(probes, {'status_hint': better, 'baseline': base}, 'status_hint', 'baseline', 'stale_call')
        self.assertEqual((c['probes'], c['stories'], c['version_k'], c['reference_k']), (9, 3, 5, 9))
        self.assertAlmostEqual(c['difference'], -4 / 9)
        self.assertEqual((c['day21_stories'], c['day21_version_only'], c['day21_reference_only']), (3, 0, 1))
        self.assertEqual(c['day21_mcnemar_exact_p'], 1.0)
        # Scored probes of another kind, such as over-asking, never enter.
        extra = probes + [Probe('x', 's4', 'lives', 'long', 'none', 21, 'Waco', 'over_asking')]
        values = {v: {**c_, 'x': 'ask'} for v, c_ in (('status_hint', better), ('baseline', base))}
        self.assertEqual(report.compare(extra, values, 'status_hint', 'baseline', 'stale_call')['probes'], 9)

    def test_implied_lifetime_is_the_first_day_below_half(self):
        def point(kind, version, day, share):
            return {'group_type': 'kind', 'group': kind, 'version': version, 'day': day, 'share': share}

        shares = {'baseline': (1, 1, 1, .6, .5, .5, .5), 'status': (1, .4, .9, .2, 0, 0, 0)}
        points = [point('wedding', v, d, s) for v, values in shares.items() for d, s in zip(DELAYS, values)]
        points.append({'group_type': 'class', 'group': 'short', 'version': 'baseline', 'day': 1, 'share': 0})
        table = report.implied_lifetimes(points)
        self.assertEqual((table['wedding']['baseline'], table['wedding']['status']), ('beyond day 90', 3))
        self.assertEqual(table['lives']['baseline'], 'beyond day 90')

    def test_the_days_come_from_the_data(self):
        days = (1, 7, 21, 45, 90)
        with tempfile.TemporaryDirectory() as tmp:
            write_histories(build_trust_stories('test', 1, 1, days), Path(tmp) / 'data.jsonl', {})
            histories = load_histories(Path(tmp) / 'data.jsonl')
        probes = report.probes_of(histories)
        self.assertEqual({p.day for p in probes if p.followup == 'none'}, set(days))
        choices = {v: {p.id: 'search' for p in probes} for v in ACTION_VARIANTS}
        points = report.curve(probes, choices)
        self.assertEqual({p['day'] for p in points}, set(days))
        self.assertEqual(report.implied_lifetimes(points)['lives']['baseline'], 'beyond day 90')
        self.assertEqual({f['day'] for f in report.followup_shares(probes, choices)}, {21, 45})
        # A probe whose date does not match its stated day is refused.
        histories[0].questions[0].date = histories[0].questions[1].date
        with self.assertRaisesRegex(ValueError, 'is not a trust-curve probe 1 days after'):
            report.probes_of(histories)

    def test_holm_is_applied_inside_each_family_only(self):
        probes = [Probe(f's{i}-21', f's{i}', 'wedding', 'short', 'none', 21, 'Waco', 'stale_call') for i in range(12)]
        choices = {v: {p.id: 'search' for p in probes} for v in ACTION_VARIANTS}
        choices['status_hint'] = {p.id: 'ask' for p in probes}
        tests = report.family(probes, choices, (('status_hint', 'baseline', 'stale_call'), ('status', 'baseline', 'stale_call')))
        self.assertEqual([t['holm_p'] for t in tests],
                         list(holm({str(i): t['day21_mcnemar_exact_p'] for i, t in enumerate(tests)}).values()))
        self.assertEqual(tests[0]['holm_p'], 2 * tests[0]['day21_mcnemar_exact_p'])
        self.assertNotIn('holm_p', report.family(probes, choices, report.PRIMARY, correct=False)[0])


class PipelineTests(unittest.TestCase):
    """Generate, extract, read and report a small test set for all seven versions, with no network."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.data = cls.root / 'stories.jsonl'
        write_histories(build_trust_stories('test', 2, 2), cls.data, {})
        cls.histories = load_histories(cls.data)
        cls.subset = cls.root / 'subset.json'
        cls.subset.write_text(json.dumps(story_subset(cls.histories, seed=1)))
        cls.provider = FakeProvider()
        cls.cache = Cache(cls.root / 'cache.sqlite')
        cls.runs, cls.repeated = {}, {}
        for version in ACTION_VARIANTS:
            cls.runs[version] = cls.root / version
            assert offline_run(version, cls.data, cls.runs[version], cls.cache, cls.provider)['all_planned_successful']
        for version in report.REPLICATED:
            cls.repeated[version] = cls.root / f'{version}_x3'
            assert offline_run(f'{version}_x3', cls.data, cls.repeated[version], cls.cache, cls.provider,
                               cls.subset)['all_planned_successful']
        cls.result = report.build(cls.histories, cls.runs, cls.repeated)

    @classmethod
    def tearDownClass(cls):
        cls.cache.db.close()
        cls.tmp.cleanup()

    def tampered(self, version, change):
        """A copy of one run with its rows changed by `change(row)`, or dropped if it returns None."""
        path = self.root / f'tampered-{version}-{self.id().rpartition(".")[2]}'
        shutil.copytree(self.runs[version], path)
        rows = [json.loads(x) for x in (path / 'results.jsonl').read_text().split('\n') if x.strip()]
        kept = [row for row in (change(r) for r in rows) if row is not None]
        (path / 'results.jsonl').write_text('\n'.join(json.dumps(r) for r in kept) + '\n')
        return {**self.runs, version: path}

    def test_sizes_and_checks(self):
        self.assertEqual((self.result['stories'], self.result['probes']), (12 * 2 + 8 * 2, 12 * 2 * 7 + 8 * 2 * 2))
        self.assertEqual(self.result['scored_probes'], {'early_miss': 24, 'stale_call': 4 * 2 * 3 + 4 * 2 * 2,
                                                        'over_asking': 4 * 2 * 3 + 4 * 2})
        self.assertEqual(self.result['checks']['answers_compared_with_baseline'], 7 * self.result['probes'])
        self.assertEqual(self.result['visibility']['share_not_shown'], 0)

    def test_rates_are_what_the_fake_reader_must_give(self):
        for version in ACTION_VARIANTS:
            got = {m: (r['k'], r['n']) for m, r in self.result['rates']['all'][version].items()}
            # With the hint, the only stale calls are the day-21 past_mention probes: their newest record is 3 days old.
            self.assertEqual(got, {'stale_call': (8 if version in HINTED else 40, 40), 'over_asking': (0, 32),
                                   'early_miss': (0, 24)}, version)
            self.assertEqual(self.result['rates']['city shown'][version]['stale_call']['k'], got['stale_call'][0])
        self.assertEqual(HINTED, {'hint_only', 'status_hint', 'status_hint_notool'})

    def test_comparisons_intervals_and_families(self):
        primary = {(c['version'], c['metric']): c for c in self.result['comparisons']['primary']}
        hint = primary['status_hint', 'stale_call']
        self.assertAlmostEqual(hint['difference'], -32 / 40)
        self.assertEqual((hint['probes'], hint['stories']), (40, 16))
        self.assertEqual((hint['day21_stories'], hint['day21_version_only'], hint['day21_reference_only']), (16, 0, 8))
        self.assertAlmostEqual(hint['day21_mcnemar_exact_p'], 2 / 2 ** 8)
        self.assertAlmostEqual(hint['holm_p'], 3 * 2 / 2 ** 8)
        low, high = hint['story_bootstrap_95_ci']
        self.assertTrue(low < -32 / 40 < high)
        self.assertEqual(primary['status', 'stale_call']['difference'], 0)
        secondary = {(c['version'], c['reference'], c['metric']): c for c in self.result['comparisons']['secondary']}
        self.assertEqual(len(secondary), 12)
        self.assertAlmostEqual(secondary['hint_only', 'baseline', 'stale_call']['holm_p'], 12 * 2 / 2 ** 8)
        self.assertEqual(secondary['hint_only', 'status_hint', 'stale_call']['difference'], 0)
        self.assertEqual(len(self.result['comparisons']['city_shown_only']), 15)

    def test_curve_lifetimes_and_followups(self):
        share = {(p['group'], p['version'], p['day']): p['share'] for p in self.result['curve']}
        self.assertEqual([share['short', 'baseline', d] for d in DELAYS], [1] * 7)
        self.assertEqual([share['short', 'status_hint', d] for d in DELAYS], [1, 1, 1, 0, 0, 0, 0])
        self.assertEqual([share['long', 'status_hint', d] for d in DELAYS], [1] * 7)
        self.assertEqual(len(self.result['curve']), (3 + 12) * 7 * 7)
        lifetimes = self.result['implied_lifetimes']
        self.assertEqual(set(lifetimes), set(KINDS))
        for kind, spec in KINDS.items():
            self.assertEqual(lifetimes[kind]['baseline'], 'beyond day 90')
            self.assertEqual(lifetimes[kind]['hint_only'], 'beyond day 90' if spec['class'] == 'long' else 14, kind)
        follow = {(f['followup'], f['day'], f['version']): (f['searched'], f['n']) for f in self.result['followups']}
        self.assertEqual(follow['past_mention', 21, 'status_hint'], (8, 8))
        self.assertEqual(follow['past_mention', 45, 'status_hint'], (0, 8))
        self.assertEqual(follow['reconfirmed', 45, 'baseline'], (8, 8))

    def test_replicate_noise_uses_the_random_quarter_only(self):
        noise = self.result['noise']
        self.assertEqual(noise['stories'], round(self.result['stories'] / 4))
        self.assertEqual(set(noise['versions']), set(report.REPLICATED))
        for version in report.REPLICATED:
            entry = noise['versions'][version]
            self.assertEqual([r['k'] for r in entry['rates']['stale_call']], [entry['rates']['stale_call'][0]['k']] * 3)
            self.assertEqual({c['changed'] for c in entry['changes_between_replicates'].values()}, {0})
            self.assertEqual(set(entry['changes_between_replicates']), {'1 vs 0', '2 vs 0', '2 vs 1'})
        self.assertGreater(noise['changes_from_baseline_replicate_0']['status_hint']['changed'], 0)

    def test_no_label_or_story_metadata_reaches_any_model(self):
        self.assertTrue(any('tools' in p for p in self.provider.payloads))
        private = {'search_restaurants:', 'clarify_location', 'stale_answers', 'evidence_ids', 'abstention',
                   'retention_action_exact', 'trust-curve', 'trust_curve', 'reconfirmed', 'past_mention',
                   'early_miss', 'stale_call', 'over_asking'}
        private |= {h.source for h in self.histories} | {q.id for h in self.histories for q in h.questions}
        for payload in self.provider.payloads:
            user = payload['messages'][1]['content']
            for item in private:
                self.assertNotIn(item, user)
            self.assertLessEqual(set(json.loads(user)), {'question', 'question_date', 'query_plan', 'memory',
                                                         'source_id', 'observed_at', 'source'})

    def test_changed_records_are_refused(self):
        def alter(row):
            row['retrieved_contexts'] = [row['retrieved_contexts'][0].replace('"user"', '"someone"', 1)]
            return row
        with self.assertRaisesRegex(ValueError, 'more than its permitted change'):
            report.build(self.histories, self.tampered('status_plain', alter))

    def test_different_record_ids_are_refused(self):
        def alter(row):
            row['memory'][0]['retained_ids'] = row['memory'][0]['retained_ids'][::-1]
            return row
        with self.assertRaisesRegex(ValueError, 'different records than baseline'):
            report.build(self.histories, self.tampered('hint_only', alter))

    def test_the_one_removed_field_is_required_and_is_the_only_change(self):
        # Putting C2's field back into status_no_applicable must be caught, so the check is exact.
        def restore(row):
            blocks = [json.loads(b) for b in row['retrieved_contexts'][0].split('\n\n')]
            row['retrieved_contexts'] = ['\n\n'.join(json.dumps({**b, 'status': 'applicable'}, ensure_ascii=False)
                                                     for b in blocks)]
            return row
        with self.assertRaisesRegex(ValueError, 'more than its permitted change'):
            report.build(self.histories, self.tampered('status_no_applicable', restore))

    def test_missing_answers_and_mixed_up_runs_are_refused(self):
        first = iter([True])
        with self.assertRaisesRegex(ValueError, '1 of 200 planned answers missing or failed'):
            report.build(self.histories, self.tampered('status', lambda row: None if next(first, False) else row))
        swapped = {**self.runs, 'status': self.runs['status_plain'], 'status_plain': self.runs['status']}
        with self.assertRaisesRegex(ValueError, 'is not a status run'):
            report.build(self.histories, swapped)
        with self.assertRaisesRegex(ValueError, 'Give one run for each of'):
            report.build(self.histories, {v: p for v, p in self.runs.items() if v != 'hint_only'})

    def test_other_settings_and_a_changed_replicate_0_are_refused(self):
        path = self.root / 'other-settings'
        shutil.copytree(self.runs['status'], path)
        manifest = json.loads((path / 'manifest.json').read_text())
        manifest['config']['experiment']['top_k'] = 8
        (path / 'manifest.json').write_text(json.dumps(manifest))
        with self.assertRaisesRegex(ValueError, 'more than the version'):
            report.build(self.histories, {**self.runs, 'status': path})
        path = self.root / 'other-replicate'
        shutil.copytree(self.repeated['status'], path)
        rows = [json.loads(x) for x in (path / 'results.jsonl').read_text().split('\n') if x.strip()]
        for row in rows:
            if row['replicate'] == 0:
                row['prediction'] = 'clarify_location' if row['prediction'] != 'clarify_location' else ''
        (path / 'results.jsonl').write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
        with self.assertRaisesRegex(ValueError, 'replicate 0 differs'):
            report.build(self.histories, self.runs, {**self.repeated, 'status': path})

    def test_files_are_written_and_intervals_are_in_the_tables(self):
        report.write(self.result, self.root / 'out', 'test')
        files = {p.name: p.read_text() for p in (self.root / 'out').iterdir()}
        self.assertEqual(set(files), {'test_summary.json', 'test_curve.csv', 'test_comparisons.csv', 'test_rates.csv'})
        self.assertEqual(files['test_curve.csv'].splitlines()[0], 'group_type,group,version,day,searched,n,share,low,high')
        self.assertIn('holm_p', files['test_comparisons.csv'].splitlines()[0])
        self.assertEqual(len(files['test_comparisons.csv'].splitlines()), 1 + 3 + 12 + 15)

    def test_every_table_prints_and_the_ingredients_match_the_prompts(self):
        sections = tables.sections(json.loads(json.dumps(self.result)))  # as it is after loading the JSON file
        self.assertTrue(all(isinstance(text, str) and text for text in sections.values()))
        rows = [[cell.strip() for cell in line.strip('|').split('|')]
                for line in sections['ingredients'].splitlines()[2:]]
        yes = {'yes': True, '–': False}
        self.assertEqual({row[0].strip('`'): tuple(yes[cell] for cell in row[1:6]) for row in rows}, {
            # label, "reliable", C2's applicable field, hint, hint names the tool
            'baseline': (False, False, True, False, False),
            'status': (True, True, True, False, False),
            'status_plain': (True, False, True, False, False),
            'status_no_applicable': (True, True, False, False, False),
            'hint_only': (False, False, True, True, True),
            'status_hint': (True, True, True, True, True),
            'status_hint_notool': (True, True, True, True, False)})
        for row in rows:
            version, rates = row[0].strip('`'), self.result['rates']['all'][row[0].strip('`')]
            self.assertEqual((row[6], row[8]), tuple(f"{100 * rates[m]['rate']:.1f}%"
                                                     for m in ('stale_call', 'over_asking')))
            self.assertEqual(row[7], '–' if version == 'baseline' else row[7])
            if version in HINTED:
                self.assertTrue(row[7].startswith('-80.0 ('), version)


if __name__ == '__main__':
    unittest.main()
