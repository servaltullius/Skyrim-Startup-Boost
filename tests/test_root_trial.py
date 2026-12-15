import copy
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from startup.walkcache.capture_root import LOGS, hashes, measurement, replay
from startup.walkcache.compare_root import MODES, paired, verify_mode

TRACE = """[I] ActiveStartupSuite v1-2-1-0
[I] SUITE_INIT1 disabled=0 pid=22
[I] ROOT_START study=1.2.0.16 installed=1 enabled=1 audit=1
[I] ROOT_DONE reached=1 aborted=0 closed=1 restored=1 owner=7 loader=7 calls=18837 native=18837 misses=18837 eligible=9000 checked=9000 skipped=0 different=0 changes=0 rejected=0 cwd=0 digest=15 span_us=420 total_us=390 api_us=330 repeat_us=210 probe_us=40
[I] SOURCE_DONE disable=0 different=0 digest=456
"""


class RootCaptureTests(unittest.TestCase):
    def test_audit(self):
        row = measurement(TRACE, 22, 7)
        verify_mode('Audit', row)
        self.assertEqual(row['search']['checked'], 9000)
        for name in ('A1', 'B1'):
            with self.assertRaises(ValueError):
                verify_mode(name, row)

    def test_window_and_owner(self):
        for old, new in [('owner=7', 'owner=8'), ('reached=1', 'reached=0'), ('closed=1', 'closed=0'),
                         ('pid=22', 'pid=21'), ('restored=1', 'restored=0'), ('native=18837', 'native=18836'),
                         ('checked=9000', 'checked=9001'), ('1-2-1-0', '1-2-0-15'), ('1.2.0.16', '1.2.0.15')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                measurement(TRACE.replace(old, new), 22, 7)
        with self.assertRaises(ValueError):
            measurement(TRACE+TRACE, 22, 7)

    def test_audit_failures(self):
        for old, new in [('different=0', 'different=1'), ('aborted=0', 'aborted=1'),
                         ('misses=18837', 'misses=18836'), ('cwd=0', 'cwd=1'), ('checked=9000', 'checked=0')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                verify_mode('Audit', measurement(TRACE.replace(old, new, 1), 22, 7))

    def test_off_and_sample(self):
        off = TRACE.replace('enabled=1 audit=1', 'enabled=0 audit=0').replace('probe_us=40', 'probe_us=0')
        off = off.replace('checked=9000', 'checked=0')
        verify_mode('A1', measurement(off, 22, 7))
        on = TRACE.replace('audit=1', 'audit=0').replace('native=18837', 'native=10037')
        on = on.replace('skipped=0', 'skipped=8800').replace('checked=9000', 'checked=200')
        verify_mode('B2', measurement(on, 22, 7))
        with self.assertRaises(ValueError):
            verify_mode('B2', measurement(on.replace('checked=200', 'checked=0'), 22, 7))

    def test_replay_drift(self):
        with patch('startup.walkcache.capture_root.load', return_value={'calls': 1}), \
             patch('startup.walkcache.capture_root.summarize', return_value={'calls': 2}):
            with self.assertRaises(ValueError):
                replay(Path('B1'))

    def test_six_logs(self):
        self.assertEqual(len(set(LOGS)), 6)
        manifest = {name+'.log': dict(current=True, sha256=sha256(b'x').hexdigest().upper()) for name in LOGS}
        with patch('startup.walkcache.capture_root.load', return_value=manifest), \
             patch.object(Path, 'read_bytes', return_value=b'x'), patch.object(Path, 'stat') as stat:
            stat.return_value.st_mtime = 4
            self.assertEqual(len(hashes(Path('B1'), 3)), 6)
            with self.assertRaises(ValueError):
                hashes(Path('B1'), 5)
            manifest['Modex.log']['sha256'] = '0'*64
            with self.assertRaises(ValueError):
                hashes(Path('B1'), 3)

    def test_pair_direction_and_exclusion(self):
        rows = {}
        for i, (name, value) in enumerate(zip(MODES, (120, 80, 79, 81, 80))):
            rows[name] = dict(start=f'2026-12-15T0{i}:00:00', end=f'2026-12-15T0{i}:10:00',
                              dll=1, ini=MODES[name], snapshot=2, caches={}, live=dict(search=dict(digest=3),
                              listener_hash=4), menu_s=value, mo_game_s=15, game_ready_s=value-15,
                              load_s=25, search_s=1, span_s=4, root_to_first_s=7, first_to_menu_event_s=45)
        self.assertEqual(paired(rows)['menu_s'], dict(off=80, on=80, pair1=-1, pair2=1, delta=0))
        for k in ('dll', 'snapshot', 'caches', 'ini'):
            broken = copy.deepcopy(rows)
            broken['B2'][k] = None
            with self.subTest(field=k), self.assertRaises(ValueError):
                paired(broken)
        rows['B2']['start'] = rows['B1']['start']
        with self.assertRaises(ValueError):
            paired(rows)


class RootReferenceTests(unittest.TestCase):
    def test_matching_unpacked_reference(self):
        folder = Path(__file__).resolve().parents[1]/'verification'
        ref = json.loads((folder/'suitePhase3/root-reference.json').read_bytes())
        image = json.loads((folder/'ghidraConnection/connection.json').read_bytes())
        self.assertEqual(ref['image'], image['reference'])
        self.assertNotEqual(ref['image'], image['installed'])
        self.assertEqual(ref['entries']['13958'], '0x1c6d40')
        self.assertEqual(ref['direct_calls']['13958'], ['0x1b984f'])
        self.assertEqual(ref['prior']['Run2'], ref['prior']['Run3'])
        source = (folder.parent/'startup/walkcache/RootTrial.cpp').read_text(encoding='utf-8')
        for field in ('caller_sha256', 'loop_sha256'):
            self.assertIn(ref[field], source)

    def test_recorded_runs(self):
        folder = Path(__file__).resolve().parents[1]/'verification/suitePhase3'
        results = json.loads((folder/'root.json').read_bytes())
        reference = json.loads((folder/'root-reference.json').read_bytes())
        self.assertEqual(results['paired'], paired(results['runs']))
        for name, row in results['runs'].items():
            live = row['live']
            verify_mode(name, live)
            self.assertEqual(set(live['logs']), set(LOGS))
            self.assertEqual(live['search']['digest'], reference['prior']['Run2']['digest'])
            self.assertEqual(row['trampoline'], 120)
            self.assertTrue(row['exact_ini'] and row['deployment_absent'])
            self.assertFalse(row['lock_after'] or row['new_crashes'])
