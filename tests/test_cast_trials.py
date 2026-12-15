import unittest
from pathlib import Path

from startup.cast.compare import measurements, verify
from startup.oar.compare import counters, load, validate_trial


class CastTrials(unittest.TestCase):
    def test_game_evidence(self):
        evidence = Path(__file__).resolve().parents[1] / 'verification'
        previous = load(evidence / 'suiteOar/trials.json')['suiteOarInput1/B1']
        runs = load(evidence / 'suiteCast/trials.json')
        audit = runs['suiteCastAudit2/B3']
        initial = runs['suiteCastAudit/B3']
        verify(initial['cast'], True)
        verify(audit['cast'], True)
        self.assertNotEqual(initial['dll_sha256'], audit['dll_sha256'])
        self.assertEqual(initial['ini_sha256'], audit['ini_sha256'])
        self.assertNotEqual(previous['dll_sha256'], audit['dll_sha256'])
        self.assertNotEqual(audit['ini_sha256'], runs['suiteCastFast1/B1']['ini_sha256'])
        for i in (1, 2):
            control, fast = runs[f'suiteCastRef{i}/B1'], runs[f'suiteCastFast{i}/B1']
            self.assertIsNone(control['cast'])
            self.assertEqual(control['dll_sha256'], previous['dll_sha256'])
            self.assertEqual(control['ini_sha256'], previous['ini_sha256'])
            self.assertEqual(fast['dll_sha256'], audit['dll_sha256'])
            self.assertEqual(fast['ini_sha256'], runs['suiteCastFast1/B1']['ini_sha256'])
            verify(fast['cast'], False)
            for trial in (control, fast):
                self.assertGreater(trial['load'], 0)
                self.assertEqual(trial['world_diff'], [])
                self.assertEqual(trial['oar_diffs'], {})
                self.assertEqual(trial['oar_digests'], previous['oar_digests'])
                self.assertTrue(trial['counts'] and trial['form_cache'])
                self.assertFalse(trial['warnings'])
                validate_trial(trial, False)
                for a, b in zip(counters(previous['oar_modules'], 'OAR_INPUT'),
                                counters(trial['oar_modules'], 'OAR_INPUT'), strict=True):
                    for key in ('base', 'requests', 'members', 'verified'):
                        self.assertEqual(a[key], b[key])

    def trace(self, audit):
        return (f'[I] Schedule0\n[I] CAST_START audit={str(audit).lower()}\n'
                '[I] CAST_DONE restored=true hits=250 negative=90 misses=3 bypass=2 '
                f'checks={250 if audit else 34} different=0 threads=3 overflow=0 native_us=293 peak_us=257 '
                'special=1 caller=0 type=0 external=1 layout=0\n[I] SUITE_DATA1\n')

    def test_audit_and_sample(self):
        self.assertEqual(measurements(self.trace(True), 'audit')['checks'], 250)
        self.assertEqual(measurements(self.trace(False), 'fast')['checks'], 34)
        self.assertIsNone(measurements('[I] Schedule0\n[I] SUITE_DATA1', 'control'))

    def test_require_accurate_and_complete_data(self):
        audit = self.trace(True)
        for old, new in [('restored=true', 'restored=false'), ('different=0', 'different=1'),
                         ('bypass=2', 'bypass=3'), ('checks=250', 'checks=200'),
                         ('overflow=0', 'overflow=1'), ('peak_us=257', 'peak_us=300'),
                         ('negative=90', 'negative=251'), ('external=1', ''), ('Schedule0', 'SUITE_DATA1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                measurements(audit.replace(old, new), 'audit')
        for mode in ('fast', 'control'):
            with self.assertRaises(ValueError):
                measurements(audit, mode)
        with self.assertRaises(ValueError):
            measurements(self.trace(False).replace('checks=34', 'checks=250'), 'fast')
        with self.assertRaises(ValueError):
            measurements(audit + audit, 'audit')
