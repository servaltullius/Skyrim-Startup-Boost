import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from startup.suite.harness.menu_metrics import extract


class MenuMetricsTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.logs = Path(folder.name)
        self.init = '[23:59:58.000] [7] [I] SUITE_INIT1 disabled=0 pid=42 modules=19\n'
        self.menu = '[00:00:00.500] [7] [I] SUITE_MENU1 pid=42\n'
        self.write('ActiveStartupSuite', self.init + self.menu)
        self.write('zzzz_TypeMode', '[2026-12-19 00:00:00.400] Loading Menu is Closed\n'
                   '[00:00:10.000] Loading Menu is Closed\n')
        self.write('SPSControls', '[00:00:00:250] first input poll, ready\n'
                   '[00:00:10.500] first input poll, ready\n')

    def write(self, name, content):
        (self.logs / f'{name}.log').write_text(content, encoding='utf-8-sig')

    def test_required_clocks_use_first_occurrence(self):
        result = extract(self.logs, 42)
        self.assertEqual(result['closed'], '00:00:00.400')
        self.assertEqual(result['poll'], '00:00:00.250')
        self.assertIsNone(result['oar'])
        self.assertIsNone(result['pglite'])
        self.assertIsNone(result['fcl'])

    def test_suite_needs_one_enabled_start_and_later_menu_for_exact_pid(self):
        for init, menu in (
            (self.init.replace('pid=42', 'pid=420'), self.menu),
            (self.init, self.menu.replace('pid=42', 'pid=420')),
            (self.init.replace('disabled=0', 'disabled=1'), self.menu),
            (self.init, ''),
            ('', self.menu + self.init),
            (self.init, self.menu + self.menu),
        ):
            with self.subTest(init=init, menu=menu):
                self.write('ActiveStartupSuite', init + menu)
                with self.assertRaisesRegex(ValueError, 'SUITE_'):
                    extract(self.logs, 42)

    def test_bad_or_missing_required_marker_fails(self):
        self.write('zzzz_TypeMode', '[25:00:00.000] Loading Menu is Closed\n'
                   '[00:00:10.000] Loading Menu is Closed\n')
        with self.assertRaisesRegex(ValueError, 'Invalid timestamp for Loading Menu'):
            extract(self.logs, 42)
        self.write('zzzz_TypeMode', '[00:00:00.000] Loading Menu is Closed\n')
        self.write('SPSControls', '[00:00:00.000] first input poll, retrying\n')
        with self.assertRaisesRegex(ValueError, 'Missing first input poll, ready'):
            extract(self.logs, 42)

    def test_diagnostics_use_startup_window_across_midnight(self):
        self.write('ActiveStartupSuite', self.init + '[00:00:00.450] OAR_DONE disable=0\n' + self.menu)
        self.write('OpenAnimationReplacer',
                   '[23:59:57.900] Total: 444ms\n'
                   '[23:59:58.200] OpenAnimationReplacer v3-0-2-0\n'
                   '[23:59:58.800] [100  ] [I] Starting directory cache...\n'
                   '[23:59:59.500] Creating replacer mods...\n'
                   '[23:59:59.800] Waiting for directory cache to complete...\n'
                   '[00:00:00.010] Directory cache complete: 14 OAR directories, 12 legacy directories,'
                   ' 30671 animation hashes (1210ms)\n'
                   '[00:00:00.100] Total: 11ms\n'
                   '[00:00:00.200] Total: 22ms\n'
                   '[00:00:00.300] Total: 33ms\n'
                   '[00:00:00.501] Total: 444ms\n')
        self.write('PGLite', '[23:59:58.220] [info] [213] Read the Mod Organizer 2 instance X: 174450 files of 4407 sources in 904 ms\n'
                   '[23:59:58.498] [info] [213] Building the file map\n'
                   '[23:59:58.499] [info] [323] Adding BSA files to file map.\n'
                   '[23:59:58.500] File map of 20 files built in 2 ms\n'
                   '[00:00:00.300] Data-load work done in 44 ms: plan 8 ms, records 9 ms\n'
                   '[00:00:00.330] waited 6 ms for it\n'
                   '[00:00:00.350] The main menu was held for 99 ms\n')
        self.write('FasterCellLookup', '[2026-12-18 23:59:59.000] Phase: kInputLoaded @ +1000 ms\n'
                   '[2026-12-19 00:00:00.100] Phase: kDataLoaded @ +2100 ms\n')
        result = extract(self.logs, 42)
        self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertEqual(result['oar']['total_ms'], [11, 22, 33])
        self.assertEqual(result['oar']['elapsed_ms'], 2250)
        self.assertEqual(result['oar']['replacers_ms'], 800)
        self.assertEqual(result['oar']['cache_elapsed_ms'], 1210)
        self.assertEqual(result['oar']['cache_wait_to_done_ms'], 210)
        self.assertEqual(result['pglite'], dict(work_ms={'total': 44, 'plan': 8, 'records': 9},
                                               instance_ms=904, file_map_ms=2, environment_wait_ms=6, hold_ms=99,
                                               file_map_start='23:59:58.498', file_map_done='23:59:58.500'))
        from startup.suite.harness.menu_metrics import workers
        self.assertEqual(workers(self.logs, 0), dict(oar_cache=100, pg_environment=213, pg_bsa=323))
        self.assertEqual(workers(self.logs, float('inf')), {})
        self.assertEqual(result['oar']['hashes'], 30671)
        self.assertEqual(result['fcl']['input_to_data_ms'], 1100)

    def test_unsupported_diagnostics_do_not_fail_measurement(self):
        self.write('OpenAnimationReplacer', '[00:00:00.100] Different format\n')
        self.write('PGLite', '[bad timestamp] Missing clock\n')
        self.write('FasterCellLookup', '[00:00:00.100] Phase: kDataLoaded @ +2100 ms\n')
        result = extract(self.logs, 42)
        self.assertIsNone(result['oar']['total_ms'])
        self.assertIsNone(result['pglite'])
        self.assertIsNone(result['fcl']['input_to_data_ms'])


class JobActivityTests(unittest.TestCase):
    def test_missing_threads_and_large_gaps_break_a_plateau(self):
        from startup.suite.harness.menu_metrics import longest_stall

        def sample(at, value, tid=12):
            thread = dict(tid=tid, priority=6, state=5, wait=37, switches_raw=int(at * 2))
            return dict(at=at, cpu=at, reads=int(at * 10), read_bytes=int(at * 1000),
                        jobs=dict(oar_cache=value), threads=dict(jobs=dict(oar_cache=thread)))
        rows = [sample(0, 1), sample(.5, None), sample(1, 1), sample(2, 1),
                sample(3, 1, 14), sample(6, 1), sample(6.5, 1), sample(7.5, 1), sample(8, 2)]
        result = longest_stall(rows)
        self.assertEqual((result['begin'], result['end'], result['samples']), (6, 7.5, 3))
        self.assertEqual(result['switches_raw'], 3)
        self.assertEqual(result['waits'], {'37': 3})
        self.assertEqual(result['reads'], 15)
        self.assertIsNone(longest_stall([]))
        self.assertIsNone(longest_stall([sample(0, 1), sample(1, 1, 2)]))


if __name__ == '__main__':
    unittest.main()
