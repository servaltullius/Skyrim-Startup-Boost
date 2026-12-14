import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'))
from perf.analyze import parse
from perf.compare import discovery
from perf.discovery import change


class SampleTests(unittest.TestCase):
    record='[I] PERF1\t44\t6\n0\t5\t15\tGame.exe\t123\t4\nENDPERF\t1\n'

    def test_partial_attribution(self):
        bins,n=parse(self.record,44)
        self.assertEqual(n,6)
        self.assertEqual(bins,{(0,5,15,'Game.exe',123):4})

    def test_reject_missing_mixed_and_malformed(self):
        for text in (self.record.split('ENDPERF')[0], self.record.replace('44','45'),
                     self.record.replace('\t6\n','\t3\n'),self.record.replace('0\t5','8\t5'),
                     self.record.replace('ENDPERF','0\t5\t15\tGame.exe\t123\t1\nENDPERF'),
                     self.record.replace('ENDPERF\t1','ENDPERF\t2')):
            with self.subTest(text=text),self.assertRaises(ValueError):
                parse(text,44)


class DiscoveryTests(unittest.TestCase):
    row='[I] OARD1 140 1500 4 45 1 9000\n'
    check='[I] OARDcheck 4 0 120\n'

    def test_checks(self):
        self.assertEqual(discovery(self.row)['wait_ms'],1)
        self.assertEqual(discovery(self.row+self.check,True)['mismatches'],0)

    def test_reject_fallback_or_different_roots(self):
        for text in ('',self.row,self.row+self.check*2,self.row*2+self.check,
                     self.row+self.check.replace('4 0','4 1'),
                     self.row+self.check.replace('4 0','5 0'),
                     self.row+self.check+'OARDfallback'):
            with self.subTest(log=text),self.assertRaises(ValueError):
                discovery(text,True)

    def test_no_instrumentation_in_timed_build(self):
        with self.assertRaises(ValueError):
            discovery(self.row+self.check)

    def test_patch_requires_exactly_one_match(self):
        for text in ('void f()', 'void main() void main()'):
            with self.assertRaises(ValueError):
                change(text,'main','g')

