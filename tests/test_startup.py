"""Regression tests for parsing and fail-closed checks in the startup reports."""
from copy import deepcopy
from datetime import datetime
from pathlib import Path
import json
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'startup'))
from profile_start import event
from kid.compare import compare


class ReportTest(unittest.TestCase):
    def test_spdlog_variants(self):
        start = datetime.fromisoformat("2026-12-12T23:59:55.123+09:00")
        for line in ("[00:00:05:544]", "[00:00:05.544]", "[2026-12-13 00:00:05.544]"):
            self.assertEqual((event(start, line) - start).total_seconds(), 10.421)
        with self.assertRaises(ValueError):
            event(start, "[2026-12-11 23:59:57.000]")
        with self.assertRaises(ValueError):
            event(start, "[23:59:51.123]")

    def setUp(self):
        self.runs = [json.loads((ROOT / 'verification/startup' / (x + '.json')).read_text(encoding='utf-8'))
                     for x in ('stock1', 'audit1', 'index1')]

    def test_compare(self):
        results = compare(self.runs)
        self.assertEqual(results['kid_distribution']['stock'], [24.203])
        self.assertEqual(results['kid_distribution']['index'], [0.926])
        self.assertLess(results['mo_to_menu']['saved'], 0)
        with self.assertRaises(ValueError):
            compare(self.runs + [deepcopy(self.runs[0])])

    def test_bad_evidence(self):
        for change in (lambda r: r[1]['groups']['Armor'].update(mismatches=1),
                       lambda r: r[2]['session'].update(modlist='changed'),
                       lambda r: r[2].update(kid_totals_sha256='changed'),
                       lambda r: r[2]['devbench'].pop('save'),
                       lambda r: r[2]['devbench'].pop('menu'),
                       lambda r: r.pop(1)):
            runs = deepcopy(self.runs)
            change(runs)
            with self.assertRaises(ValueError):
                compare(runs)

    def test_both_dependency_orders(self):
        runs = [json.loads(p.read_text(encoding='utf-8'))
                for p in (ROOT / 'verification/startup').glob('*.json')
                if p.stem.startswith(('index', 'audit', 'stock'))]
        result = compare(runs)
        self.assertEqual(len(result['kid_distribution']['index']), 4)
        self.assertEqual(len(result['kid_distribution']['stock']), 2)
        self.assertGreater(result['kid_distribution']['saved'], 25)
        self.assertLess(result['mo_to_menu']['saved'], 0)
        with self.assertRaises(ValueError):
            compare([r for r in runs if r['session']['label'] != 'stock2'])
        diff = next(r for r in runs if r['session']['label'] == 'index2')
        diff['kid_totals_sha256'] = self.runs[0]['kid_totals_sha256']
        with self.assertRaises(ValueError):
            compare(runs)


if __name__ == '__main__':
    unittest.main()
