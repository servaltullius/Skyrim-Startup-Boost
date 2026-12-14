from pathlib import Path
import unittest
from startup.sharedstrings.verify import measure,stats
from startup.sharedstrings.build_profile import replace
from startup.schedule.verify_stopped import evidence,stacks,plugin_rows
from tempfile import TemporaryDirectory

MSG=('[SharedString1] at kDataLoaded pid=3 mode=1 stopped=0 probes=3100 matched=200 verified=3100 '
     'different=0 direct=53 ambiguous=2 shifted=37 extra=1048576\n'
     '[BSStringPoolFast] SUMMARY at kDataLoaded: on, CI 4123 (hits 4000, misses 123, fb 0), '
     'CS 1600 (hits 200, misses 1400, fb 0), seeded 65536 buckets (2754 entries), releases 428, '
     'missWalks 1, indexed 18741/18814 (3.0 MiB), checks 1577, MISMATCHES 0\n')
ERR=(AssertionError,ValueError,RuntimeError)


class Sharing(unittest.TestCase):
    def test_audit(self):
        self.assertEqual(measure(MSG,3,1)['verified'],3100)
        with self.assertRaises(ERR):stats([])
        for a,b in [('stopped=0','stopped=1'),('matched=200','matched=150'),('extra=1048576','extra=0'),
                    ('different=0','different=1'),('verified=3100','verified=3099'),('direct=53','direct=1'),
                    ('pid=3','pid=4'),('MISMATCHES 0','MISMATCHES 1'),('fb 0','fb 9')]:
            with self.subTest(a=a):
                with self.assertRaises(ERR):measure(MSG.replace(a,b),3,1)
        with self.assertRaises(ERR):measure(MSG+MSG,3,1)

    def test_fast(self):
        msg=MSG.replace('mode=1','mode=2').replace('extra=1048576','extra=0').replace(
            'verified=3100','verified=50').replace('/18814','/0')
        self.assertEqual(measure(msg,3,2)['exact_entries'],0)
        for fit in [msg.replace('verified=50','verified=10'),msg.replace('/0','/100'),msg.replace('probes=3100','probes=4000')]:
            with self.assertRaises(ERR):measure(fit,3,2)
        save=msg.replace('kDataLoaded','kPreLoadGame').replace(': on,',': OFF,').replace('MISMATCHES 0','MISMATCHES 0; freed')
        self.assertEqual(measure(save,3,2,'kPreLoadGame')['hits'],200)
        with self.assertRaises(ERR):measure(save.replace('; freed',''),3,2,'kPreLoadGame')

    def test_only_selected_compilation_flags_change(self):
        self.assertEqual(replace(['a','b','c'],{'b':'x'}),['a','x','c'])
        for a in ['z','b']:
            with self.assertRaises(ERR):replace(['b','b'],{a:'z'})


class Stalled(unittest.TestCase):
    def test_closed_cycle_and_false_positives(self):
        nodes=[[8,3,115,33],[6,6],[8,3,135,23],[1,6],[8,3,115,55]]
        case=lambda rows: {'115':{'cycle':True,'nodes':rows}}
        self.assertEqual(evidence(case(nodes),115),135)
        for bad in [nodes[:-1],nodes[:-1]+[[8,3,213]],nodes[:1]+[[1,6]]+nodes[2:]]:
            with self.assertRaises(ERR):evidence(case(bad),115)

    def test_stack_frames(self):
        self.assertEqual(stacks('123\n ntdll +aaa\n SkyrimSE +c11\n777\n SkyrimSE +584\n'),
                         {123:[0xc11],777:[0x584]})
        with self.assertRaises(ERR):stacks('123\n123\n')

    def test_same_items_only(self):
        with TemporaryDirectory() as d:
            a,b=Path(d)/'a',Path(d)/'b'
            a.write_bytes(b'# game\n*item\nanother\n')
            b.write_bytes(b'# MO2\r\n*item\r\nanother\r\n')
            self.assertEqual(plugin_rows(a,b)['starred'],1)
            for text in (b'*item\n*another\n',b'another\n*item\n',b'*item\n'):
                b.write_bytes(text)
                with self.assertRaises(ERR):plugin_rows(a,b)
