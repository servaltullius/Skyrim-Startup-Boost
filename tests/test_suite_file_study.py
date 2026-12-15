import unittest

from startup.suite.file_study import EVENT, IMAGES, analyze, classify, concentration, crdw_window, missing_imports, wall
from startup.suite.observe_tree import markers


def event(start, finish, path=23, flags=1, thread=4, module=0, api=0, error=0):
    return EVENT.pack(start, finish, path, flags, thread, module, 127, api, 0x657370, error)


def replay(*events):
    return analyze(b''.join(events), len(events), [(4, 10, 200, 'first'), (4, 200, 300, 'second')],
                   {'SkyrimSE.exe': 33, 'CRDW.dll': 1})


class FileStudyTests(unittest.TestCase):
    def test_intersection_and_threads(self):
        result = replay(event(1, 25), event(8, 40, thread=6), event(190, 250))
        self.assertEqual(result['first']['ms'], .0025)
        self.assertEqual(result['second']['ms'], .005)
        self.assertEqual(result['first']['repeat'], 1)
        self.assertEqual(result['second']['repeat'], 0)
        self.assertEqual(result['first']['clipped'], 2)

    def test_results_options_and_modules(self):
        row = replay(event(10, 20), event(21, 30, error=2), event(31, 40, error=2),
                     event(41, 50, flags=2), event(51, 60, module=1))['first']
        self.assertEqual((row['repeat'], row['changed']), (1, 1))
        self.assertEqual(row['repeat_ms'], .0009)
        self.assertEqual(next(r['status'] for r in row['groups'] if r['repeat']), 'missing')
        self.assertEqual(row['groups'][0]['suffix'], 'esp')

    def test_enumeration_advances_are_not_duplicates(self):
        row = replay(event(10, 11, api=5), event(12, 15, api=5), event(20, 22, api=5, error=18))['first']
        self.assertEqual(row['repeat'], 0)
        self.assertEqual(classify(5, 18), 'end')
        self.assertEqual(classify(12, 3), 'other_error')

    def test_reject_bad_trace(self):
        for records in [(event(14, 10),), (event(1, 12), event(11, 20)), (event(1, 12)[:-1],),
                        (event(1, 12, api=8),)]:
            with self.assertRaises(ValueError):
                replay(*records)

    def test_stale_capture(self):
        with self.assertRaises(ValueError):
            analyze(event(0, 30), 1, [(4, 10, 20, 'x')], {'SkyrimSE.exe': 1}, (5, 40))

    def test_tree_log(self):
        self.assertEqual(markers(b'inithooks called instance C:\\game\\SkyrimSE.exe:10'), [])
        self.assertEqual(markers(b'tree mod_organizer_instance_7 size now 268,435,456 B\r\n'
                                 b'inithooks called instance in process C:\\game\\SkyrimSE.exe:100 (info)\n'),
                         [('mod_organizer_instance_7', 268435456), ('SkyrimSE', 100)])

    def test_short_repeat_window_is_scoped_to_the_same_site_and_result(self):
        start = wall(1000)
        data = b''.join(event(start+x, start+x+100, api=3, error=e) for x, e in
                        [(1, 2), (500, 2), (30000, 2), (30400, 0), (33000, 2)])
        info = concentration(data, 4, start, start+100000, start+200000, [])
        site, = info['missing_sites']
        self.assertEqual(site['calls'], 4)
        self.assertEqual(site['repeat'], 2)
        self.assertEqual(site['within_ms']['1'], .01)
        self.assertEqual(site['within_ms']['10'], .02)

    def test_boundary_call_stays_unassigned(self):
        listeners = [dict(utc_ns=s * 10**9, observed_ms=10, plugin=str(s)) for s in (1000, 1001)]
        a = wall(1000)
        data = event(a, a+99999) + event(a+100000, a+10000000)
        info = concentration(data, 4, a-2, a-1, a, listeners)
        self.assertFalse(info['listener_calls'])
        data += event(wall(1001), wall(1001)+100000)
        info = concentration(data, 4, a-2, a-1, a, listeners)
        self.assertEqual(info['listener_calls'], {'1001': dict(calls=1, ms=10)})

    def test_exact_import_inventory(self):
        lines = [f'FILE_IMPORT image={name} mask=32767 skipped=0' for name in IMAGES[:-1]]
        lines[0] = lines[0].replace('32767', '32766')
        warnings = '[12:00:00.000] [1] [W] Failed to find KERNEL32.dll (CreateFileA)\n'
        text = warnings + '\n'.join(lines)
        self.assertEqual(missing_imports(text), 1)
        for bad in (warnings + text, text.replace('FileA', 'FileW'), text.replace('[W]', '[E]'),
                    text.replace('skipped=0', 'skipped=1')):
            with self.assertRaises(ValueError):
                missing_imports(bad)

    def test_crdw_wall_interval_excludes_game_and_other_threads(self):
        data = event(3, 4, module=1, api=3, thread=5) + event(10, 30, module=1, api=3)
        data += event(31, 40) + event(41, 50, module=1, api=5, error=18)
        info = crdw_window(data, 4, 0, 2, 60)
        self.assertEqual((info['opens'], info['advances'], info['calls_ms']), (1, 1, .0029))
        self.assertEqual(info['first_to_last_s'], .000004)
