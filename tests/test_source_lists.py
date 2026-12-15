import re
import unittest
from pathlib import Path

from startup.oar.compare import load, validate_trial

from startup.sources.compare import load_accel, module


def summary(name='kDataLoaded', time='1.42'):
    return f"""[info] SUMMARY at {name}: stage 3, calls 70, MISMATCHES 0, time spent 2.02 s
[info] audit of the whole table: 42 entries, 42 answered by the index with themselves, duplicates 0, wrong-first 0, missing 0, stale 0, nulls 0: CLEAN
[info] site 4 (ID 14623 + 144, calls 14569): calls 60, own list 1, found 19, appended 40, engine {time} s, wrapper 1.50 s
[info] threads: calls from other threads 0 (0 other thread ids), calls that overlapped another call 0
[info] LARGE REFS SUMMARY at {name}: stage 3, calls 9, engine walks skipped 8, MISMATCHES 0, time spent 0.1 s (engine 0.04 s, set 0.01 s, checking walks 0.05 s)
[info] list changes seen: ID 18215 appends 16 (16 into an existing set)
[info] digest of every removal and append the engine asked for, in order: ABCD
[info] audit of every list: CLEAN
"""


def suite(audit=False):
    return f"""[I] Schedule0
[I] SOURCE_START installed=true audit={str(audit).lower()} ctor=ABC
[I] SOURCE_DONE disable=0 calls=44 candidates=39 checked={39 if audit else 3} skipped={0 if audit else 36} hits=4 added={40 if audit else 4} different=0 growth=2 add_us=20 hit_us=10 fast_us={0 if audit else 12} rows=42 digest=123
[I] SUITE_DATA1
"""


class SourceTests(unittest.TestCase):
    def test_recorded_trials(self):
        root = Path(__file__).resolve().parents[1] / 'verification'
        original = load(root / 'suiteOar/trials.json')['suiteOarInput1/B1']
        rows = load(root / 'suiteSources/trials.json')
        audit, = [r for r in rows.values() if r['mode'] == 'audit']
        self.assertEqual({r['mode'] for r in rows.values()}, {'control', 'fast', 'audit', 'preliminary'})
        for name, row in rows.items():
            with self.subTest(name=name):
                validate_trial(row, False)
                self.assertFalse(row['warnings'])
                stage = row['accel']['kDataLoaded']
                for key in ('total', 'calls', 'rows', 'appended', 'found', 'refs', 'walks_skipped'):
                    self.assertEqual(stage[key], audit['accel']['kDataLoaded'][key])
                if row['mode'] in ('control', 'fast'):
                    self.assertIsNotNone(row['load'])
                    self.assertIn('kPostLoadGame', row['accel'])
                    self.assertEqual(row['world_diff'], [])
                    self.assertEqual(row['oar_digests'], original['oar_digests'])
                m = row['source']
                if row['mode'] == 'control':
                    self.assertIsNone(m)
                    self.assertEqual(row['dll_sha256'], original['dll_sha256'])
                    self.assertEqual(row['ini_sha256'], original['ini_sha256'])
                    continue
                self.assertEqual(m['digest'], audit['source']['digest'])
                self.assertEqual(m['different'], 0)
                self.assertEqual(m['added'] + m['skipped'], stage['appended'])
                self.assertEqual(m['checked'] + m['skipped'], m['candidates'])
                self.assertEqual(m['skipped'] > 0, row['mode'] == 'fast')
                if row['mode'] == 'fast':
                    self.assertEqual(row['dll_sha256'], audit['dll_sha256'])

    def test_separate_summaries(self):
        text = summary() + summary('kPostLoadGame', '1.79')
        self.assertEqual(load_accel(text, False)['kDataLoaded']['engine'], 1.42)
        self.assertEqual(load_accel(text, False)['kPostLoadGame']['engine'], 1.79)
        for malformed in (summary(), text + summary(), text.replace('stale 0', 'stale 1'),
                          text.replace('MISMATCHES 0', 'MISMATCHES 1'), text.replace('own list 1', 'own list 3'),
                          text.replace('other threads 0', 'other threads 2')):
            with self.assertRaises(ValueError):
                load_accel(malformed, False)

    def test_native_and_filtered(self):
        stage = load_accel(summary(), True)['kDataLoaded']
        self.assertEqual(module(suite(), 'fast', stage)['skipped'], 36)
        self.assertEqual(module(suite(True), 'audit', stage)['checked'], 39)
        self.assertIsNone(module('', 'control', stage))
        for mode in ('control', 'audit'):
            with self.assertRaises(ValueError):
                module(suite(), mode, stage)

    def test_counts_and_teardown(self):
        stage = load_accel(summary(), True)['kDataLoaded']
        for field in ('calls', 'candidates', 'checked', 'added', 'rows', 'skipped', 'hits', 'fast_us', 'digest'):
            with self.assertRaises(ValueError):
                module(re.sub(field + r'=\d+', field + '=0', suite()), 'fast', stage)
        for field in ('different', 'disable'):
            with self.assertRaises(ValueError):
                module(suite().replace(field + '=0', field + '=1'), 'fast', stage)
