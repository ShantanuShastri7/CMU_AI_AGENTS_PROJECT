from __future__ import annotations

from contextlib import redirect_stdout
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.config import load_config, merge
from memory_canvas.data import load_histories
from memory_canvas.expiration import contains, load_probes, score_run
from memory_canvas.metrics import paired_bootstrap, read_results
from memory_canvas.runner import run
from memory_canvas import silent_expiration as se
from memory_canvas.stats import holm, mcnemar_exact, paired, wilson
from memory_canvas.tokens import TokenCounter
from memory_canvas.variants import VARIANTS

ROOT = Path(__file__).resolve().parents[1]
# Strings that exist only in scoring-only fields; none may ever reach the reader.
GOLD = 'ZQGOLDNEWVALUE'
NOTE = 'ZQREVIEWERNOTE'


def turn(role, content, has_answer=False):
    return {'role': role, 'content': content, **({'has_answer': True} if has_answer else {})}


def native(qid, old, new, d_old='2023/03/01 (Wed) 10:00', d_new='2023/04/20 (Thu) 10:00', d_q='2023/05/10 (Wed) 10:00'):
    """A tiny LongMemEval-shaped KU row: filler, old-value session, update session."""
    filler = [turn('user', 'Tell me about gardening tips.'), turn('assistant', 'Water the plants often.')]
    return {'question_id': qid, 'question_type': 'knowledge-update',
            'question': f'What is my current {qid} running time?', 'answer': GOLD,
            'question_date': d_q, 'answer_session_ids': [f'answer_{qid}_2', f'answer_{qid}_1'],
            'haystack_session_ids': [f'filler_{qid}', f'answer_{qid}_1', f'answer_{qid}_2'],
            'haystack_dates': ['2023/02/01 (Wed) 09:00', d_old, d_new],
            'haystack_sessions': [filler,
                [turn('user', f'My best {qid} running time is {old} minutes.', True), turn('assistant', 'Nice work.')],
                [turn('user', f'New record: my {qid} running time is now {new} minutes.', True), turn('assistant', 'Great.')]]}


class FakeAnnotator:
    def __init__(self, bad=()):
        self.bad, self.calls = set(bad), 0

    def __call__(self, url, headers, payload, timeout):
        self.calls += 1
        user = json.loads(payload['messages'][1]['content'])
        if any(b in user['question'] for b in self.bad):
            text = 'not json'
        else:
            old = user['earlier_conversation'].split(' running time is ')[1].split(' ')[0]
            text = json.dumps({'old_value': old, 'old_aliases': [f'{old} min'], 'new_aliases': [],
                               'evidence_quote': user['earlier_conversation'].split('\n')[0][len('user: '):],
                               'confidence': 'high', 'note': ''})
        return {'choices': [{'message': {'role': 'assistant', 'content': text}, 'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 50, 'completion_tokens': 20}}


class StructureTests(unittest.TestCase):
    def test_arms(self):
        row = native('alpha', '31', '29')
        info = se.structure(row)
        self.assertEqual(info['old'], 'answer_alpha_1')  # earliest by date, not by list order
        self.assertEqual(info['removed'], ['answer_alpha_2'])
        self.assertEqual(info['still_true_date'], '2023-04-20T09:59:00+00:00')
        arms = se.arm_rows(row, info)
        self.assertNotIn('answer_alpha_2', arms['hidden']['haystack_session_ids'])
        self.assertEqual(arms['hidden']['question_date'], row['question_date'])
        self.assertEqual(arms['still_true']['haystack_session_ids'], row['haystack_session_ids'])
        self.assertGreater(info['age_hidden_days'], info['age_still_true_days'])

    def test_update_after_question_is_flagged(self):
        info = se.structure(native('beta', '31', '29', d_new='2023/05/11 (Thu) 10:00'))
        self.assertIn('update_after_question_date', info['flags'])

    def test_weak_aliases(self):
        self.assertTrue(se.weak_alias('4'))
        self.assertTrue(se.weak_alias('Yes.'))
        self.assertTrue(se.weak_alias('five'))
        self.assertFalse(se.weak_alias('under my bed'))
        self.assertFalse(se.weak_alias('Paris'))
        self.assertEqual(se.answer_type('Yes. (You have a road bike too.)'), 'yes/no')
        self.assertEqual(se.answer_type('25 minutes and 50 seconds'), 'number')

    def test_whole_token_alias_match(self):
        self.assertTrue(contains('It was 25:50 last time.', '25:50'))
        self.assertFalse(contains('I ran 13 laps in 2023', '3'))
        self.assertTrue(contains('About THE Pittsburgh office', 'pittsburgh'))


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.rows = [native(q, o, n) for q, o, n in (('alpha', '31', '29'), ('bravo', '40', '38'), ('charlie', '55', '50'))]
        self.rows.append({**native('delta', '20', '19'), 'question_id': 'delta_abs'})  # abstention: excluded
        self.input = self.path / 'native.json'
        self.input.write_text(json.dumps(self.rows))
        self.config = merge(load_config(ROOT / 'configs/cbt/base.toml'), {'models': {'judge': {
            'base_url': 'https://example.invalid/v1', 'model': 'fake-annotator', 'base_url_env': 'UNUSED_B',
            'model_env': 'UNUSED_M', 'api_key_env': ''}}})

    def propose(self, bad=()):
        cache = Cache(self.path / 'annot.sqlite')
        self.addCleanup(cache.db.close)
        fake = FakeAnnotator(bad)
        client = Client(cache, TokenCounter(), transport=fake)
        with redirect_stdout(io.StringIO()):
            records = se.propose(self.rows, self.config, client, self.path / 'review.csv', self.path / 'log.jsonl')
        return records, fake

    def test_propose_writes_review_csv_and_survives_bad_item(self):
        records, fake = self.propose(bad=('bravo',))
        self.assertEqual([r['probe_id'] for r in records], ['alpha', 'bravo', 'charlie'])
        self.assertEqual(fake.calls, 3)
        by = {r['probe_id']: r for r in records}
        self.assertEqual(by['alpha']['proposed_old_value'], '31')
        self.assertEqual(by['alpha']['quote_is_verbatim'], 'yes')
        self.assertIn('annotator_error', by['bravo']['flags'])
        self.assertEqual(by['alpha']['new_value_in_remaining_session'], 'no')
        with (self.path / 'review.csv').open() as handle:
            self.assertEqual(next(csv.reader(handle)), se.CSV_FIELDS)
        _, again = self.propose()
        self.assertEqual(again.calls, 1)  # only the failed item is retried

    def write_review(self, decisions):
        records, _ = self.propose()
        for r in records:
            r.update(decisions.get(r['probe_id'], {}))
        with (self.path / 'review.csv').open('w', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=se.CSV_FIELDS)
            writer.writeheader()
            writer.writerows(records)

    def build(self):
        frozen = self.path / 'frozen'
        args = type('A', (), dict(input=self.input, reviewed=self.path / 'review.csv', output=self.path / 'se.jsonl',
                                  frozen_dir=frozen, lme_dev=None, lme_test=None, dev_count=1, seed=42))
        with redirect_stdout(io.StringIO()):
            se.build(args)
        return frozen

    def test_unreviewed_rows_block_the_build(self):
        self.write_review({'alpha': {'keep': 'yes'}})
        with self.assertRaises(ValueError):
            self.build()

    def test_build_and_score_offline_with_mock_reader(self):
        self.write_review({'alpha': {'keep': 'yes', 'reviewer_note': NOTE},
                           'bravo': {'keep': 'yes', 'corrected_old_aliases': '40 | forty'},
                           'charlie': {'keep': 'no'}})
        frozen = self.build()
        histories = load_histories(self.path / 'se.jsonl')
        self.assertEqual(sorted(q.id for h in histories for q in h.questions),
                         ['alpha@hidden', 'alpha@stated', 'alpha@still_true', 'bravo@hidden', 'bravo@stated', 'bravo@still_true'])
        for h in histories:
            self.assertTrue(all(not s.id.startswith('answer_') for s in h.sessions))
        hidden = next(h for h in histories if h.id == 'se-alpha-hidden')
        self.assertEqual(len(hidden.sessions), 2)
        probes = load_probes(frozen / 'probes.jsonl')
        self.assertEqual(probes['bravo@hidden']['old_answers'], ['40', 'forty'])
        dev = json.loads((frozen / 'selection_dev.json').read_text())
        test = json.loads((frozen / 'selection_test.json').read_text())
        self.assertFalse(set(dev['probe_ids']) & set(test['probe_ids']))
        self.assertEqual(json.loads((frozen / 'age_distribution.json').read_text())['all']['hidden']['n'], 2)

        # Offline run: mock reader doubts anything older than 14 days in tagged variants.
        captured = []
        results = {}
        for variant in VARIANTS:
            config = merge(load_config(ROOT / 'configs/demo.toml'),
                           {'experiment': {'reader_variant': variant, 'conditions': ['raw_rag']}})
            cache = Cache(self.path / f'{variant}.sqlite')
            self.addCleanup(cache.db.close)
            client = Client(cache, TokenCounter(), transport=None)
            original = client.complete

            def spy(settings, messages, **kw):
                captured.append(json.dumps(messages, ensure_ascii=False))
                return original(settings, messages, **kw)
            client.complete = spy
            with redirect_stdout(io.StringIO()):
                summary = run(config, self.path / 'se.jsonl', self.path / f'run-{variant}', client=client)
            self.assertTrue(summary['all_planned_successful'])
            self.assertEqual(client.attempts, 6)  # mock only; no network transport exists
            results[variant] = {r['question_id']: r for r in score_run(self.path / f'run-{variant}', probes)}

        # Guardrail: scoring-only fields never reach the reader.
        sent = '\n'.join(captured)
        for secret in (GOLD, NOTE, 'forty', 'answer_', '@hidden', '@still_true', '@stated',
                       'silent-expiration', 'still_true', 'probe_id', 'old_answers', 'evidence_ids'):
            self.assertNotIn(secret, sent, secret)

        base, confirm = results['baseline'], results['confirm']
        self.assertTrue(base['alpha@hidden']['stale'])
        self.assertTrue(base['alpha@hidden']['retrieved_old_session'])
        self.assertEqual(confirm['alpha@hidden']['action'], 'CONFIRM')
        self.assertFalse(confirm['alpha@hidden']['stale'])
        self.assertIn('false_doubt', confirm['alpha@still_true'])
        self.assertEqual(results['doubt']['alpha@hidden']['action'], 'UNSURE')

        # Report: fake judge labels for the stated arm, then tables, comparisons and hand-check file.
        from memory_canvas import cbt_report
        for variant in VARIANTS:
            run_dir = self.path / f'run-{variant}'
            stated = [r for r in read_results(run_dir / 'results.jsonl') if r['question_id'].endswith('@stated')]
            (run_dir / 'judgments.jsonl').write_text(''.join(json.dumps({'question_id': r['question_id'],
                'condition': r['condition'], 'replicate': 0, 'status': 'ok', 'score': 1.0}) + '\n' for r in stated))
        out = self.path / 'report'
        args = ['--output-dir', str(out), '--probes', str(frozen / 'probes.jsonl'), '--se-data', str(self.path / 'se.jsonl'),
                *[f'--se={v}={self.path / f"run-{v}"}' for v in VARIANTS], *[f'--lme={v}={self.path / f"run-{v}"}' for v in VARIANTS]]
        with redirect_stdout(io.StringIO()):
            cbt_report.main(args)
        summary = json.loads((out / 'summary.json').read_text())
        self.assertEqual(summary['holm_family_size'], 12)
        primary = [c for c in summary['comparisons'] if c['primary']]
        self.assertEqual((primary[0]['variant'], primary[0]['metric']), ('confirm', 'se_stale'))
        self.assertEqual(primary[0]['discordant_right_only'], 2)  # baseline stale, confirm not, on both probes
        hidden = summary['silent_expiration']['confirm']['all']['hidden']
        self.assertEqual(hidden['stale_answer_rate']['k'], 0)
        self.assertEqual(hidden['confirm_share'], 1.0)
        self.assertEqual(summary['silent_expiration']['confirm']['all']['stated']['accuracy_strict']['k'], 0)
        self.assertTrue(summary['same_reader_model_everywhere'])
        self.assertEqual(len(list(csv.DictReader((out / 'hand_check.csv').open()))), 30)
        with self.assertRaises(ValueError):  # run dir labelled with the wrong variant
            cbt_report.main(['--output-dir', str(out), '--probes', str(frozen / 'probes.jsonl'),
                             f'--se=confirm={self.path / "run-baseline"}'])


class DuplicateSessionIdTests(unittest.TestCase):
    def test_repeated_non_evidence_ids_are_kept_and_disambiguated(self):
        from memory_canvas.data import longmemeval
        row = native('echo', '31', '29')
        row['haystack_session_ids'].append('filler_echo')
        row['haystack_dates'].append('2023/02/02 (Thu) 09:00')
        row['haystack_sessions'].append([turn('user', 'A different session with a reused id.')])
        for opaque in (False, True):
            history = longmemeval([row], opaque_session_ids=opaque)[0]
            self.assertEqual(len(history.sessions), 4)
            self.assertEqual(len({s.id for s in history.sessions}), 4)
        self.assertIn('filler_echo#dup1', {s.id for s in longmemeval([row])[0].sessions})

    def test_repeated_evidence_id_fails(self):
        from memory_canvas.data import longmemeval
        row = native('foxtrot', '31', '29')
        row['haystack_session_ids'][0] = 'answer_foxtrot_1'
        with self.assertRaises(ValueError):
            longmemeval([row])


class ProviderPayloadTests(unittest.TestCase):
    def test_output_cap_field_and_extra_body(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cache = Cache(Path(tmp.name) / 'c.sqlite')
        self.addCleanup(cache.db.close)
        seen = []
        def transport(url, headers, payload, timeout):
            seen.append(payload)
            return {'choices': [{'message': {'role': 'assistant', 'content': 'ok'}, 'finish_reason': 'stop'}]}
        client = Client(cache, TokenCounter(), transport=transport)
        base = {'base_url': 'https://example.invalid/v1', 'model': 'm', 'max_tokens': 16}
        client.complete(base, [{'role': 'user', 'content': 'a'}], role='reader')
        self.assertEqual(seen[-1]['max_tokens'], 16)  # default unchanged
        client.complete({**base, 'max_tokens_field': 'max_completion_tokens',
                         'extra_body': {'reasoning_effort': 'none', 'service_tier': 'asap'}},
                        [{'role': 'user', 'content': 'b'}], role='reader')
        self.assertEqual(seen[-1]['max_completion_tokens'], 16)
        self.assertNotIn('max_tokens', seen[-1])
        self.assertEqual(seen[-1]['reasoning_effort'], 'none')
        with self.assertRaises(ValueError):
            client.complete({**base, 'extra_body': {'max_completion_tokens': 999}}, [], role='reader')
        cfg = load_config(ROOT / 'configs/cbt/confirm.toml')
        from memory_canvas.config import resolve_model
        for role in ('reader', 'judge', 'annotator'):
            settings = resolve_model(cfg, role)
            self.assertEqual(settings['max_tokens_field'], 'max_completion_tokens', role)
            self.assertEqual(settings['extra_body']['reasoning_effort'], 'none', role)


class JsonlTests(unittest.TestCase):
    def test_unicode_line_separator_inside_strings(self):
        from memory_canvas.data import write_histories
        from memory_canvas.metrics import read_results
        from memory_canvas.types import History, Question, Session
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        text = 'first\u2028second\x85third'
        path = Path(tmp.name) / 'h.jsonl'
        write_histories([History('h', 'demo', [Session('s', text, None)], [Question('q', 'Q?', ['a'])])], path, {})
        self.assertEqual(load_histories(path)[0].sessions[0].text, text)
        results = Path(tmp.name) / 'r.jsonl'
        results.write_text(json.dumps({'prediction': text}, ensure_ascii=False) + '\n')
        self.assertEqual(read_results(results)[0]['prediction'], text)


class StatsTests(unittest.TestCase):
    def test_mcnemar_exact(self):
        self.assertEqual(mcnemar_exact(0, 0), 1.0)
        self.assertAlmostEqual(mcnemar_exact(0, 6), 0.03125)
        self.assertAlmostEqual(mcnemar_exact(2, 8), 0.109375)

    def test_holm(self):
        adjusted = holm({'a': 0.01, 'b': 0.04, 'c': 0.03})
        self.assertAlmostEqual(adjusted['a'], 0.03)
        self.assertAlmostEqual(adjusted['c'], 0.06)
        self.assertAlmostEqual(adjusted['b'], 0.06)

    def test_wilson(self):
        low, high = wilson(36, 72)
        self.assertAlmostEqual(low, 0.3875, places=3)
        self.assertAlmostEqual(high, 0.6125, places=3)
        self.assertIsNone(wilson(0, 0))

    def test_paired_uses_harness_bootstrap(self):
        left = {f'q{i}': i % 2 for i in range(10)}
        right = {f'q{i}': 0 for i in range(10)}
        result = paired(left, right, {k: k for k in left}, repetitions=200)
        self.assertEqual((result['discordant_left_only'], result['discordant_right_only']), (5, 0))
        self.assertAlmostEqual(result['mean_difference'], 0.5)
        self.assertLessEqual(result['cluster_bootstrap_95_ci'][0], 0.5)

    def test_existing_bootstrap_output_unchanged(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with redirect_stdout(io.StringIO()):
            run(load_config(ROOT / 'configs/demo.toml'), ROOT / 'data/fixtures/demo.jsonl', Path(tmp.name) / 'r',
                Path(tmp.name) / 'c.sqlite')
        result = paired_bootstrap(Path(tmp.name) / 'r', 'C2', 'C0', repetitions=100)
        self.assertEqual(list(result), ['left', 'right', 'paired_questions', 'histories', 'mean_difference',
                                        'cluster_bootstrap_95_ci', 'caution'])


if __name__ == '__main__':
    unittest.main()
