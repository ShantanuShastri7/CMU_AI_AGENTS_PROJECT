from __future__ import annotations

from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from memory_canvas.config import load_config
from memory_canvas.data import load_histories
from memory_canvas.metrics import latest_results
from memory_canvas.runner import run

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('warm_cache', ROOT / 'scripts/warm_cache.py')
warm_cache = importlib.util.module_from_spec(spec)
spec.loader.exec_module(warm_cache)
DEMO = ROOT / 'data/fixtures/demo.jsonl'


class WarmCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_shards_cover_every_chosen_probe_once(self):
        histories = load_histories(DEMO)
        everything = [q.id for h in histories for q in h.questions]
        for shards in (1, 2, 50):
            parts = warm_cache.shard_selections(histories, None, shards)
            self.assertEqual(sorted(q for p in parts for q in p['question_ids']), sorted(everything))
        chosen = set(everything[:2])
        parts = warm_cache.shard_selections(histories, chosen, 2)
        self.assertEqual({q for p in parts for q in p['question_ids']}, chosen)

    def test_merging_keeps_existing_entries(self):
        for name, rows in (('main', [('a', '1')]), ('part', [('a', '2'), ('b', '3')])):
            db = sqlite3.connect(self.root / name)
            db.execute('CREATE TABLE cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
            db.executemany('INSERT INTO cache VALUES (?, ?)', rows)
            db.commit()
            db.close()
        self.assertEqual(warm_cache.merge_caches(self.root / 'main', [self.root / 'part']), 1)
        db = sqlite3.connect(self.root / 'main')
        self.addCleanup(db.close)
        self.assertEqual(dict(db.execute('SELECT * FROM cache')), {'a': '1', 'b': '3'})

    def test_a_shard_reads_the_shared_cache_and_writes_only_its_own(self):
        shared = warm_cache.Cache(self.root / 'shared cache.sqlite')  # the space must survive the URI
        shared.put('a', 1)
        shared.db.close()
        before = (self.root / 'shared cache.sqlite').read_bytes()
        layered = warm_cache.LayeredCache(self.root / 'own.sqlite', self.root / 'shared cache.sqlite')
        self.addCleanup(layered.db.close)
        self.addCleanup(layered.shared.close)
        self.assertEqual((layered.get('a'), layered.get('b')), (1, None))
        layered.put('b', 2)
        layered.put('a', 3)
        self.assertEqual((layered.get('a'), layered.get('b')), (3, 2))  # its own entries come first
        self.assertEqual((self.root / 'shared cache.sqlite').read_bytes(), before)
        alone = warm_cache.LayeredCache(self.root / 'alone.sqlite', self.root / 'missing.sqlite')
        self.addCleanup(alone.db.close)
        self.assertIsNone(alone.get('a'))

    def test_a_warmed_cache_replays_to_the_same_results_with_no_new_requests(self):
        config = ROOT / 'configs/demo.toml'
        with redirect_stdout(io.StringIO()):
            direct = run(load_config(config), DEMO, self.root / 'direct', self.root / 'direct.sqlite')
            # As a script, the way it is used: worker processes must be able to import it.
            output = subprocess.run([sys.executable, str(ROOT / 'scripts/warm_cache.py'), '--config', str(config),
                                     '--data', str(DEMO), '--cache', str(self.root / 'cache.sqlite'),
                                     '--work-dir', str(self.root / 'warm'), '--shards', '3', '--workers', '2'],
                                    capture_output=True, text=True, check=True).stdout
            replay = run(load_config(config), DEMO, self.root / 'replay', self.root / 'cache.sqlite')
        report = json.loads(output.strip().split('\n')[-1])
        self.assertEqual((report['shards'], report['workers'], report['failed_rows']), (3, 2, 0))
        self.assertEqual(json.loads((self.root / 'warm/warm_summary.json').read_text()), report)
        self.assertGreater(report['attempts_per_second'], 0)
        self.assertGreaterEqual(report['busy_seconds'], 0)  # the mock is too fast to measure
        self.assertLessEqual(report['worker_use'], 1)
        self.assertTrue(direct['all_planned_successful'] and replay['all_planned_successful'])
        invocation = json.loads((self.root / 'replay/invocations.jsonl').read_text().strip())
        self.assertEqual(invocation['physical_api_attempts'], 0)
        ignore = {'latency_seconds', 'cache_hits_in_execution'}
        rows = [[{k: v for k, v in r.items() if k not in ignore} for r in latest_results(self.root / name / 'results.jsonl')]
                for name in ('direct', 'replay')]
        self.assertEqual(rows[0], rows[1])


if __name__ == '__main__':
    unittest.main()
