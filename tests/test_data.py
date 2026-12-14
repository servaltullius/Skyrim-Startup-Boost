import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'startup'))
from data.compare import parse, summary


class LiveWalkTests(unittest.TestCase):
    sample = """VerifiedSearch v1: AVX512F
[SourceFileLists] Stage=3, CompareFirst=4096, SampleEvery=64
[LargeRefs] Stage=3, CompareFirst=4096, SampleEvery=64
[info] SUMMARY at kDataLoaded: stage 3, calls 5010, MISMATCHES 0, time spent 1.99 s (engine 1.89 s, index 0.10 s)
engine function ran 4500 times, 4100 of them only to check an answer
audit of the whole table: 400 entries, 400 answered by the index with themselves, duplicates 0, wrong-first 0, missing 0, stale 0, nulls 0: CLEAN
LARGE REFS SUMMARY at kDataLoaded: stage 3, calls 4200, engine walks skipped 4161, MISMATCHES 0, time spent 1.00 s (engine 0.60 s, set 0.03 s, checking walks 0.37 s)
set said "may be listed" 39 (engine walked), "in no list" 4161; full walks done to check 4097 of which 0 found the FormID; set a superset by 0 (said "may be", was not)
ID 18215 appends 71 (71 into an existing set), ID 18214 RNAM loads 49
digest of every removal and append the engine asked for, in order: ABCDEF0123456789
all 3 worldspaces: lists now 4 (both maps), 160 FormIDs listed, 10 emptied slots; sets 100 FormIDs
audit of every list: CLEAN
large refs: data load over; from here on the engine walks on every call
"""

    def test_membership_and_runtime_path(self):
        result = parse(self.sample, 'fast')
        self.assertEqual(result['counts']['checks'], 4097)
        self.assertEqual(result['timings']['checks'], .37)
        self.assertEqual(result['counts']['before_appends'], 89)
        base = self.sample.split('\n', 1)[1]
        self.assertEqual(parse(base, 'base'), result)
        with self.assertRaises(ValueError):
            parse(base, 'fast')

    def test_incomplete_or_changed(self):
        for before, after in [('AVX512F','scalar'),('Every=64','Every=128'),('check 4097','check 4096'),
                              ('which 0','which 1'),('MISMATCHES 0','MISMATCHES 1'),
                              ('39 (engine','38 (engine'), ('audit of every list: CLEAN','dirty'),
                              ('400 answered','399 answered'), ('large refs: data load over;', '')]:
            with self.subTest(before=before), self.assertRaises(ValueError):
                parse(self.sample.replace(before, after), 'fast')

    def test_audit_is_separate(self):
        test = 'VerifiedSearch audit checks=4097 different=0\n' + self.sample
        audit, fast = parse(test, 'audit'), parse(self.sample, 'fast')
        self.assertEqual(audit.pop('same_input'), dict(checks=4097, different=0))
        self.assertIsNone(fast.pop('same_input'))
        self.assertEqual(audit, fast)
        for text, mode in [(test,'fast'),(self.sample,'audit'),(test.replace('different=0','different=1'),'audit'),
                           (test.replace('checks=4097','checks=4096'),'audit')]:
            with self.assertRaises(ValueError):
                parse(text, mode)

    def test_save_cannot_hide_failure(self):
        post = self.sample.split('large refs: data load over;')[0].replace('kDataLoaded','kPostLoadGame')
        self.assertEqual(parse(self.sample+post,'fast'), parse(self.sample,'fast'))
        with self.assertRaises(ValueError):
            parse(self.sample+post.replace('MISMATCHES 0','MISMATCHES 1'),'fast')

    def test_reversed_pair_and_negative_result(self):
        self.assertEqual(summary([12,16,15,16]), dict(original=14,selected=15.5,saved=-1.5,pairs=[-4,1]))
        with self.assertRaises(ValueError):
            summary([12,16,15])
