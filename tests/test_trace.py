"""Synthetic checks for the SkyrimLoadTrace format and phase attribution."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'startup'/'trace'))
import metrics
import report


def example():
    return ('[log] TRACE1\t1000\t1000\t2000\t2\t100\t0\n'
            'T\t22\nF\t1\t' + 'A.esp'.encode().hex() + '\n'
            'B\t1\tNPC_\t0\t120\t190\t3\t60\t25\n'
            'B\t0\tNPC_\t3\t300\t360\t2\t50\t30\n'
            'B\t1\tCELL\t2\t800\t900\t1\t100\t100\n'
            'T\t23\nF\t1\t' + '한글.esm'.encode().hex() + '\n'
            'B\t1\tCELL\t1\t120\t195\t1\t75\t75\n'
            'END\t4\n')


class TimingTests(unittest.TestCase):
    def test_loading_worker_only(self):
        _, rows = metrics.parse(example())
        info, groups = metrics.window(rows[:3], 100, 950, 33, 2, cache_writer=22)
        self.assertEqual(info['focus'], 'cache_writer')
        self.assertEqual(info['measured']['main']['calls'], 0)
        self.assertEqual(groups['file']['cache_writer','A.esp'].total, 160)  # Load + LoadEdit
        self.assertEqual(groups['stage']['cache_writer','init'].total, 50)

    def test_world_details_are_not_added_twice(self):
        data = example().replace('NPC_', 'WRLD').replace(
            'T\t22\n', 'T\t22\nW\t60\t300\t329\nW\t55\t340\t359\n')
        meta, rows = metrics.parse(data)
        self.assertEqual(len(meta['world_rows']), 2)
        self.assertEqual(len(rows), 4)
        with self.assertRaises(ValueError):
            metrics.parse(data.replace('340\t359', '340\t370'))
        with self.assertRaises(ValueError):
            metrics.parse(data.replace('W\t55\t340\t359\n',''))

    def test_thread_overlap_and_nested_time(self):
        _, rows = metrics.parse(example())
        info, groups = metrics.window(rows, 100, 850, 22, 2)
        self.assertEqual(groups['file']['main', 'A.esp'].total, 60)
        self.assertEqual(groups['file']['other', '한글.esm'].total, 75)
        self.assertEqual(groups['stage']['main','init'].total, 50)
        self.assertEqual(info['measured']['main']['calls'], 5)
        self.assertEqual(info['ambiguous']['main']['calls'], 1)
        self.assertEqual(metrics.gaps(rows, 100, 850), [(260,700), (95,200), (0,20)])

    def test_truncation_and_bad_data(self):
        for old,new in [('END\t4',''), ('END\t4','END\t3'),
                        ('100\t0\n','100\t1\n'), ('2000', '99999999'),
                        ('\t60\t25','\t75\t25'), ('B\t0\tNPC_', 'B\t1\tNPC_'),
                        ('B\t1\tCELL', 'B\t2\tCELL'), ('T\t23', 'T\t22')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                metrics.parse(example().replace(old, new))

    def test_clip(self):
        _, rows = metrics.parse(example())
        info, groups = metrics.window(rows, 190, 700, 22, 5)
        self.assertNotIn('file', groups)
        self.assertEqual(info['outside']['main']['calls'], 1)
        self.assertEqual(info['ambiguous']['main']['calls'], 3)
        self.assertEqual(info['ambiguous']['other']['calls'], 1)

    def test_mismatched_trial(self):
        a = dict(label='a', begin='a', config={'mods': 'a'}, trace='absent')
        with self.assertRaises(ValueError):
            report.compare([a,a])
        with self.assertRaises(ValueError):
            report.compare([a, dict(a, label='b', begin='b', config={'mods':'b'})])

    def test_all_sources_and_missing_keys(self):
        _, rows = metrics.parse(example())
        _, a = metrics.window(rows, 20, 950, 22, 5)
        _, b = metrics.window(rows, 200, 500, 22, 5)
        with TemporaryDirectory(dir=ROOT/'.local') as d:
            report.save_tables(Path(d), {'one': a, 'two': b})
            table = (Path(d)/'file.csv').read_text(encoding='utf-8-sig')
            self.assertIn('한글.esm,1', table)
            self.assertIn(',,,', table)
        self.assertEqual(report.safe_cell('=dynamic.esp'), "'=dynamic.esp")

    def test_coverage_matches_active_files_only(self):
        _, rows = metrics.parse(example())
        _, a = metrics.window(rows, 20, 950, 22, 5)
        with TemporaryDirectory(dir=ROOT/'.local') as d:
            out = Path(d)
            names, implicit = out/'plugins.txt', out/'implicit.txt'
            names.write_text('# header\n*a.esp\nignored.esp\n*missing.esl\n', encoding='utf-8')
            implicit.write_text('한글.esm\n', encoding='utf-8')
            status = report.coverage({'run':a}, names, implicit, out)
            self.assertEqual((status['observed_in_all'],status['active']), (2,3))
            self.assertIn('missing.esl,0', (out/'unobserved.csv').read_text(encoding='utf-8-sig'))
            implicit.write_text('Other.esm', encoding='utf-8')
            with self.assertRaises(ValueError):
                report.coverage({'run':a}, names, implicit, out)


if __name__ == '__main__':
    unittest.main()
