from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import asdict
import io
import json
from pathlib import Path
import tempfile
import unittest

from memory_canvas.api import Cache, Client
from memory_canvas.data import context_accounting, write_histories
from memory_canvas.memory import FactCanvas
from memory_canvas.metrics import latest_results, paired_bootstrap, summarize
from memory_canvas.normalization import normalization_audit
from memory_canvas.runner import run
from memory_canvas.tokens import TokenCounter
from memory_canvas.types import Fact, History, QueryPlan, Question, Session


def fact(attribute, value, ordinal, scope=''):
    return Fact(str(ordinal), 'Example Entity', attribute, value, 'source', value, ordinal, scope=scope)


class NormalizationTests(unittest.TestCase):
    def values(self, facts, condition='C2'):
        store = FactCanvas(History('h', 'demo', [], []), facts, TokenCounter(), memory_tokens=3000)
        view = store.retrieve('Example Entity', QueryPlan(), condition, None)
        return [json.loads(block)['value'] for block in view.text.split('\n\n') if block]

    def test_citizenship_alias_and_type_scope_resolve_update(self):
        facts = [fact('citizenship', 'old country', 0), fact('citizen_of', 'new country', 1, 'citizenship')]
        self.assertEqual(facts[0].key, facts[1].key)
        self.assertEqual(self.values(facts), ['new country'])
        self.assertEqual(set(self.values(facts, 'C0')), {'old country', 'new country'})
        self.assertEqual(set(self.values(facts, 'C3')), {'old country', 'new country'})

    def test_mechanical_separators_and_current_scope(self):
        facts = [fact('head of state', 'old leader', 0, 'current'), fact('head_of_state', 'new leader', 1)]
        self.assertEqual(self.values(facts), ['new leader'])

    def test_sport_and_known_for_aliases(self):
        for before, after, scope in [('associated sport', 'sport', 'sports'), ('famous_for', 'known for', '')]:
            facts = [fact(before, 'old value', 0, scope), fact(after, 'new value', 1)]
            self.assertEqual(self.values(facts), ['new value'])

    def test_context_qualifiers_and_non_equivalent_relations_are_preserved(self):
        self.assertNotEqual(fact('address', 'a', 0, 'home').key, fact('address', 'b', 1, 'work').key)
        self.assertNotEqual(fact('benefit', 'a', 0, 'France').key, fact('benefit', 'b', 1, 'Germany').key)
        self.assertNotEqual(fact('citizenship', 'a', 0).key, fact('nationality', 'b', 1).key)
        self.assertNotEqual(fact('birth city', 'a', 0).key, fact('birth country', 'b', 1).key)
        self.assertNotEqual(fact('director of', 'a', 0).key, fact('director', 'b', 1).key)

    def test_raw_fact_ids_quotes_and_scopes_do_not_change(self):
        facts = [fact('citizenship', 'old', 0, 'country'), fact('citizen of', 'new', 1, 'citizenship')]
        before = [asdict(f) for f in facts]
        for condition in ('C0', 'C1', 'C2', 'C3'):
            self.values(facts, condition)
        self.assertEqual(before, [asdict(f) for f in facts])
        audit = normalization_audit(facts)
        self.assertEqual(audit['raw_keys'], 2)
        self.assertEqual(audit['canonical_keys'], 1)


class ContextAccountingTests(unittest.TestCase):
    def histories(self, different_source_ids=False, different_dates=False):
        source = 'Atlas owner is Alice.'
        return [History('sh', 'demo', [Session('s', source, '2026-01-01')],
                    [Question('q1', 'First owner question?', ['Alice']), Question('q2', 'Second owner question?', ['Alice'])]),
                History('mh', 'demo', [Session('other' if different_source_ids else 's', source,
                    '2026-02-01' if different_dates else '2026-01-01')],
                    [Question('q3', 'Third owner question?', ['Alice'])])]

    def test_duplicate_sources_share_context_and_ingestion_denominator(self):
        data = context_accounting(self.histories())
        self.assertEqual(len(data['context_groups']), 1)
        self.assertEqual(len(data['ingestion_groups']), 1)
        self.assertEqual(next(iter(data['ingestion_groups'].values()))['questions'], 3)

    def test_context_clustering_ignores_ids_but_ingestion_cost_does_not(self):
        data = context_accounting(self.histories(different_source_ids=True))
        self.assertEqual(len(data['context_groups']), 1)
        self.assertEqual(len(data['ingestion_groups']), 2)

    def test_observation_dates_are_part_of_context_identity(self):
        data = context_accounting(self.histories(different_dates=True))
        self.assertEqual(len(data['context_groups']), 2)

    def test_runner_amortizes_each_method_once_over_shared_context(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            data = root/'data.jsonl'
            write_histories(self.histories(), data, {})
            config = {'models': {'reader': {'base_url': 'https://example.invalid/v1', 'model': 'fake'}},
                      'experiment': {'conditions': ['C0', 'C2'], 'extraction': 'llm'}}
            extraction_calls = []
            def transport(url, headers, payload, timeout):
                if payload['messages'][0]['content'].startswith('Extract grounded'):
                    extraction_calls.append(1)
                    content = json.dumps({'facts': [{'entity': 'Atlas', 'attribute': 'owner', 'value': 'Alice',
                                                     'quote': 'Atlas owner is Alice.'}]})
                else:
                    content = 'Alice'
                return {'choices': [{'message': {'role': 'assistant', 'content': content}, 'finish_reason': 'stop'}],
                        'usage': {'prompt_tokens': 90, 'completion_tokens': 9}}
            cache = Cache(root/'cache.sqlite')
            try:
                client = Client(cache, TokenCounter(), transport=transport)
                with redirect_stdout(io.StringIO()):
                    summary = run(config, data, root/'run', client=client)
            finally:
                cache.db.close()
            self.assertTrue(summary['all_planned_successful'])
            self.assertEqual(summary['unique_contexts'], 1)
            self.assertEqual(summary['unique_ingestion_streams'], 1)
            self.assertEqual(len(extraction_calls), 1)
            rows = latest_results(root/'run/results.jsonl')
            for condition in ('C0', 'C2'):
                group = [r for r in rows if r['condition'] == condition]
                self.assertEqual(sum(r['amortized_ingest_usage']['input_tokens'] for r in group), 90)
                self.assertTrue(all(r['ingestion_amortization_questions'] == 3 for r in group))
            contrast = paired_bootstrap(root/'run', repetitions=100)
            self.assertEqual(contrast['histories'], 2)
            self.assertEqual(contrast['contexts'], 1)
            self.assertIsNone(contrast['cluster_bootstrap_95_ci'])


if __name__ == '__main__':
    unittest.main()
