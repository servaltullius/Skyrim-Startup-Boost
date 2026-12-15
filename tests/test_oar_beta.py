import unittest
from pathlib import Path

from startup.oar.compare import load, validate_trial
from startup.oar.compare_beta import attributes
from startup.suite import package_suite


class BetaTrial(unittest.TestCase):
    def test_file_coverage(self):
        prefix = 'OAR_SCAN audit=false restored=true failed=false opens=5 advances=50 queries=43 '
        counts = 'matched=40 checks=8 served=32 different=0 status_us=24 enum_us=19'
        line = prefix + counts
        self.assertEqual(attributes([line], 'fast')['served'], 32)
        self.assertIsNone(attributes([], 'control'))
        audit = line.replace('audit=false', 'audit=true').replace('checks=8 served=32', 'checks=40 served=0')
        self.assertEqual(attributes([audit], 'audit')['checks'], 40)
        for bad in (line.replace('different=0', 'different=1'), line.replace('restored=true', 'restored=false'),
                    line.replace('failed=false', 'failed=true'), line.replace('served=32', 'served=31'),
                    line.replace('checks=8', 'checks=0'), line.replace('matched=40', 'matched=45')):
            with self.assertRaises(ValueError):
                attributes([bad], 'fast')
        for mode in ('control', 'audit'):
            with self.assertRaises(ValueError):
                attributes([line], mode)

    def test_recorded_beta(self):
        folder = Path(__file__).resolve().parents[1] / 'verification/suiteBeta1'
        runs = load(folder / 'trials.json')
        receipt = load(folder / 'package.json')
        self.assertEqual(receipt['version'], package_suite.BETA_VERSION)
        self.assertEqual(receipt['dll']['sha256'], package_suite.BETA.dll.sha256)
        self.assertEqual(receipt['ini']['sha256'], package_suite.BETA.ini.sha256)
        self.assertEqual({row['mode'] for row in runs.values()}, {'audit', 'fast', 'control'})
        for tag, row in runs.items():
            with self.subTest(tag=tag):
                self.assertEqual(row['dll_sha256'], receipt['dll']['sha256'])
                self.assertFalse(row['warnings'])
                validate_trial(row, False)
                self.assertEqual(attributes(row['oar_modules'], row['mode']), row['attributes'])
                if row['mode'] == 'fast':
                    self.assertEqual(row['ini_sha256'], receipt['ini']['sha256'])
                if row['mode'] != 'audit':
                    self.assertEqual(row['oar_diffs'], {})
                    self.assertEqual(row['world_diff'], [])
                    self.assertGreater(row['load'], 0)
