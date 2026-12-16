import unittest
from pathlib import Path
from unittest.mock import patch

from startup.oar.capture_oarfcl import combo_settings, measure
from startup.oar.compare_oarfcl import COMBO_MODES, combo_pairs, compare


def suite(enabled=1, verify=1):
    lines = ['ActiveStartupSuite v1-2-1-4', f'SUITE_INIT1 modules={15+3*enabled} pid=1',
             'SUITE_DATA1 pid=1 menu=1 trampoline=120', 'SUITE_MENU1 pid=1',
             'SOURCE_DONE digest=9095302068080396876 disable=0 different=0', 'OAR_DONE disable=0',
             'D3DEND1 hits=118 compile=2 compile2=116 native=0 bypass=0 failed=0 ioErrors=0 outstanding=0',
             'KID_INDEX installed=true audit=false', 'OAR_PROJECTS installed=true audit=false',
             'KID_DONE items=91436 total=271716103 missed=0 fallback=0 disable=0']
    if enabled:
        lines += ['FCL_COMPLETION installed=1 audit=0', 'OAR_BATCH_START installed=1 audit=0',
                  'FCL_DONE skipped=1 polls=1 joined=1 disable=0',
                  'OAR_ADD gets=205 adds=205 waits=205 wait_ns=11 get_ns=12 add_ns=45 disable=0',
                  'KID_TRIAL active=1 audit=0', 'QUERY_START installed=true',
                  'QUERY_RESULT audit=false failed=false queries=48141 total=3 candidates=1 checks=12 '
                  'different=0 roots=25764 visits=21 hits=20 verified=10 lookup_us=1 reference_us=1 deps_us=1',
                  'QUERY_END disable=0', 'KID_SEARCH paths=367 used=367 path_checks=131 '
                  'words=3719 indexed=3718 observed=180']
    for i, (total, lists, rows, skipped, bypassed, submods, visits) in enumerate((
            (3320100,1054,21496,3122,3290588,3150,3150),
            (6794328,2103,43560,6405,6734395,3324,6462)), 1):
        if enabled:
            lines.append(f'OAR_BATCH projects={i} submods={submods} visits={visits} skipped={skipped} '
                         f'bypassed={bypassed} proven=12 different=0')
        if verify:
            lines.append(f'OAR_END lists={lists} rows={rows} ties=5 order_diff=0 flag_diff=0 invalid=0 ns=100')
        lines += ['OAR_RESULT names=4 lists=2 rows=3', 'OAR_INPUT verified=2',
                  'OAR_NAMES calls=2 new=2 existing=0 hashes=0 native=0 checked=1 different=0',
                  f'OAR_ORDER lists={lists} updates={total-enabled*bypassed} stationary=12 checked=1 different=0']
    return ''.join('[I] '+row+'\n' for row in lines)


class ReleaseMeasurements(unittest.TestCase):
    def test_beta2_has_no_phase3_dependencies(self):
        text = suite().replace('1-2-1-4', '1-2-1-6').replace('modules=18', 'modules=16')
        with self.assertRaises(ValueError):
            measure(text, 1, 1, 0, 1, release=True)
        clean = '\n'.join(line for line in text.splitlines() if 'SOURCE_DONE' not in line)
        self.assertEqual(measure(clean, 1, 1, 0, 1, release=True)['mode'], 'verify')
        for broken in (clean.replace('joined=1', 'joined=0'), clean.replace('modules=16', 'modules=18'),
                       clean.replace('order_diff=0', 'order_diff=1'), clean.replace('flag_diff=0', 'flag_diff=1')):
            with self.assertRaises(ValueError):
                measure(broken, 1, 1, 0, 1, release=True)


class ComboTrial(unittest.TestCase):
    def test_settings(self):
        ini = (b'base\n[FclCompletion]\nEnabled=1\nAudit=0\n[OarBatch]\nEnabled=1\nAudit=0\n'
               b'VerifyEnd=1\n[KidTrial]\nEnabled=1\nAudit=0')
        self.assertEqual(combo_settings(ini,b'base'), (1,0,1))
        for bad in (ini.replace(b'Enabled=1',b'Enabled=0',1), ini.replace(b'Audit=0',b'Audit=1'),
                    ini.replace(b'Enabled=1',b'Enabled=0'), ini.replace(b'base',b'other')):
            with self.assertRaises(ValueError):
                combo_settings(bad,b'base')

    def test_modes(self):
        for enabled, verify, mode in ((0,0,'control'),(1,0,'fast'),(1,1,'verify')):
            self.assertEqual(measure(suite(enabled,verify),1,enabled,0,verify)['mode'],mode)

    def test_end_requires_complete_fast_path(self):
        for old,new in [('order_diff=0','order_diff=1'),('flag_diff=0','flag_diff=1'),
                        ('invalid=0','invalid=1'),('lists=2103','lists=1049'),('rows=43560','rows=22064'),
                        ('ties=5','ties=0'),('ns=100','ns=0'),('skipped=3122','skipped=0'),
                        ('joined=1','joined=0'),('modules=18','modules=17'),('indexed=3718','indexed=0')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                measure(suite().replace(old,new),1,1,0,1)

    def test_no_end_in_abba(self):
        for enabled in (0,1):
            with self.assertRaises(ValueError):
                measure(suite(enabled,1),1,enabled,0,0)
        with self.assertRaises(ValueError):
            measure(suite(1,0),1,1,0,1)

    def test_verify_never_in_timing(self):
        runs = {name:dict(start=f'2026-12-15T12:0{i}:00', end=f'2026-12-15T12:0{i}:30',
                          dll='a', snapshot='same', caches={}, ini=mode, combined_s=value)
                for i, ((name,mode), value) in enumerate(zip(COMBO_MODES.items(), [100,9,6,5,10,200], strict=True))}
        data = combo_pairs(runs, ('combined_s',))
        self.assertEqual(data['combined_s'],dict(off=9.5,on=5.5,pair1=-3,pair2=-5,delta=-4))
        runs['Verify2']['ini']='other'
        with self.assertRaises(ValueError):
            combo_pairs(runs, ('combined_s',))
        runs['Verify2']['ini']='verify'
        runs['B2']['dll']='changed'
        with self.assertRaises(ValueError):
            combo_pairs(runs, ('combined_s',))

    def test_wrong_mode_rejected(self):
        with patch('startup.oar.compare_oarfcl.replay',return_value={'mode':'fast'}):
            with self.assertRaisesRegex(ValueError,'Unexpected mode'):
                compare(Path('.'),combo=True)
