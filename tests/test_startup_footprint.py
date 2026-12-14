from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from startup.archivefirst.measure import summarize, SEQUENCE
from startup.footprint.census import estimate
from startup.footprint.timing import compare, events


class FootprintTest(unittest.TestCase):
    def test_priority_and_skipped_files(self):
        with TemporaryDirectory() as folder:
            override, mod, data = [Path(folder).resolve()/k for k in ('override','mod','data')]
            for p in (override,mod,data):
                p.mkdir()
            (mod/'root').mkdir()
            for name,s in [('meta.ini','state'),('root/file','x'),('File_KID.ini','text'),
                           ('test.bsa.mohidden','hide'),('shared.dds','smaller'),('test.bsa','123')]:
                (mod/name).write_text(s, encoding='ascii')
            (override/'Shared.dds').write_text('A', encoding='ascii')
            (data/'TEST.bsa').write_text('base', encoding='ascii')
            info = estimate([override,mod,data], {'test.bsa'})
            self.assertEqual(info['counts']['files'],3)
            self.assertEqual(info['counts']['overrides'],2)
            self.assertEqual(info['counts']['bytes'],8)
            self.assertEqual(info['groups']['dds']['bytes'],1)
            self.assertEqual(info['possible_rules']['kid']['files'],1)

    def test_date_rollover_and_exclude_save_load(self):
        t = dict(game='2026-05-01T23:59:50+09:00',menu='2026-05-02T00:00:23+09:00')
        lines = '\n'.join(['[23:59:52:000] first', '[00:00:10.010] second',
                          '[00:00:23.000] menu', '[00:00:27.299] outside'])
        times = [x.isoformat(timespec='milliseconds') for x, _ in events(lines,t)]
        self.assertEqual(times,['2026-05-01T23:59:52.000+09:00','2026-05-02T00:00:10.010+09:00'])

    def test_direct_footprint_and_drift(self):
        a = dict(positive_lines=4, enabled_mods=3, empty_separators=1, counts={'bytes':11},
                 groups={'active_bsa':{'bytes':6}, 'dds':{'bytes':5}}, volume={'free':9},
                 possible_rules={'ini':{'files':1,'bytes':2}})
        providers = {'ini':{'present':1,'loose':1}}
        self.assertEqual(compare(a,a,providers)['missing_bytes'],2)
        with self.assertRaises((ValueError,RuntimeError,AssertionError)):
            compare(a,{**a,'enabled_mods':2},providers)

    def test_alternating_scratch_reads(self):
        rows = [dict(mode=m,first_ms=10 if m=='native' else 5,repeat_ms=1,
                     first_faults=2,repeat_faults=2,hash='a',listing='s',fmt='105',layout={},
                     checked=10,decoded_bytes=100,logical=200) for m in SEQUENCE]
        self.assertEqual(summarize(rows)['first_ms']['paired'],[-5]*4)
        rows[-1]['hash'] = 'other'
        with self.assertRaises(ValueError):
            summarize(rows)
