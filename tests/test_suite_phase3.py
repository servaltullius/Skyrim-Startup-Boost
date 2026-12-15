import unittest

from startup.suite.compare_phase3 import discovery, pixels


class Phase3Tests(unittest.TestCase):
    def test_discovery(self):
        line = 'OAR_DISCOVERY dirs=301 expected=3 observed=3 matches=true skipped=20 walk_us=24 validate_us=3'
        self.assertEqual(discovery([line], 'fast')['expected'], 3)
        self.assertEqual(discovery([line.replace('skipped=20', 'skipped=0')], 'audit')['dirs'], 301)
        self.assertIsNone(discovery([], 'control'))
        for before, after in [('true', 'false'), ('observed=3', 'observed=2'),
                              ('skipped=20', 'skipped=0'), ('validate_us=3', 'validate_us=0')]:
            with self.assertRaises(ValueError):
                discovery([line.replace(before, after)], 'fast')
        with self.assertRaises(ValueError):
            discovery([line, line], 'fast')

    def test_pixels(self):
        trace = ('] PIXIMAGE1 4 3000 2 1 0 0 1 100\n] PIXLINE1 3 150 1 2 0 0 0 200\n'
                 '] PIXEND1 false 0\n] PIXSAVE1 false 1 2\n')
        self.assertEqual(pixels(trace, 'fast')['PIXIMAGE1']['skipped'], 1)
        menu = trace.split('] PIXSAVE1')[0]
        self.assertEqual(pixels(menu, 'fast', menu_only=True)['PIXIMAGE1']['checked'], 2)
        with self.assertRaises(ValueError):
            pixels(menu, 'fast')
        with self.assertRaises(ValueError):
            pixels(trace.replace('PIXSAVE1 false', 'PIXSAVE1 true'), 'fast', menu_only=True)
        audit = trace.replace('3000 2 1', '3000 3 0').replace('150 1 2', '150 3 0')
        self.assertEqual(pixels(audit, 'audit')['PIXLINE1']['checked'], 3)
        for bad in (trace.replace('false 0', 'false 1'), trace.replace('0 0 1 100', '0 1 1 100'),
                    trace.replace('PIXSAVE1 false', 'PIXSAVE1 true'), audit):
            with self.assertRaises(ValueError):
                pixels(bad, 'fast')
        with self.assertRaises(ValueError):
            pixels(trace, 'audit')
        with self.assertRaises(ValueError):
            pixels(trace, 'control')
