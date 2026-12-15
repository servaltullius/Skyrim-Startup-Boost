import unittest
from pathlib import Path

from startup.pluginfiles.compare import io_stats, measured_read_us, same_work
from startup.oar.compare import load, validate_trial


class FileProbe(unittest.TestCase):
    def test_measured_game_streams(self):
        root = Path(__file__).resolve().parents[1] / 'verification'
        original = load(root / 'suiteOar/trials.json')['suiteOarInput1/B1']
        runs = load(root / 'suiteFiles/trials.json')
        workload = same_work(runs)
        self.assertGreater(workload['short_reads'], 0)
        self.assertGreater(workload['opens'], workload['closed'])
        for name, row in runs.items():
            with self.subTest(name=name):
                validate_trial(row, False)
                self.assertFalse(row['warnings'])
                self.assertTrue(row['form_cache'])
                if row['load'] is not None:
                    self.assertEqual(row['world_diff'], [])
                    self.assertEqual(row['oar_digests'], original['oar_digests'])
                if row['mode'] == 'control':
                    self.assertIsNone(row['io'])
                    self.assertEqual(row['dll_sha256'], original['dll_sha256'])
                    self.assertEqual(row['ini_sha256'], original['ini_sha256'])
                else:
                    self.assertGreater(measured_read_us(row), 0)
        for i in (1, 2):
            eager = runs[f'suiteMapFast{i}/B1']
            hot = runs[f'suiteHotFast{i}/B1']
            self.assertEqual(eager['dll_sha256'], runs['suiteMapAudit/B3']['dll_sha256'])
            self.assertEqual(hot['dll_sha256'], runs['suiteHotNative/B3']['dll_sha256'])
            self.assertEqual(eager['ini_sha256'], hot['ini_sha256'])
            self.assertNotEqual(hot['ini_sha256'], runs['suiteHotNative/B3']['ini_sha256'])
            self.assertLess(hot['io']['end']['mapped'], eager['io']['end']['mapped'])

    def test_never_add_deferred_setup_twice(self):
        row = dict(mode='mapped', io=dict(phases=[dict(read_us=35), dict(read_us=120)],
                                         delivery={}, end=dict(map_us=17, unmap_us=28)))
        self.assertEqual(measured_read_us(row), 200)
        row['io']['delivery']['warmup'] = 4
        self.assertEqual(measured_read_us(row), 183)
        row['mode'] = 'audit'
        self.assertEqual(measured_read_us(row), 155)

    @staticmethod
    def sample(audit):
        phase = ('opens=3 open_us=25 reads=4 read_us=17 bytes=16 seeks=2 seek_us=3 tells=1 tell_us=1 '
                 'closed=1 close_us=2 failed=1 short_reads=0 small=4 wide_seek=1 text=0 reused=0')
        mapping = ('mapped=4 mapped_bytes=40 map_us=10 released=4 unmap_us=8 copy_us=4 '
                   'reads_checked=8 checked_bytes=32 position_checks=12' if audit else
                   'mapped=0 mapped_bytes=0 map_us=0 released=0 unmap_us=0 copy_us=0 '
                   'reads_checked=0 checked_bytes=0 position_checks=0')
        return (f'[I] FILES_START audit={str(audit).lower()}\n[I] Schedule0\n'
                f'[I] FILES_IO phase=0 {phase}\n[I] FILES_IO phase=1 {phase}\n'
                f'[I] FILES_DONE restored=true remaining=2 dropped=0 {mapping} different=0 faults=0\n'
                '[I] SUITE_DATA1\n')

    def test_native_and_shadow(self):
        self.assertIsNone(io_stats('', 'control'))
        self.assertEqual(io_stats(self.sample(False), 'native')['end']['remaining'], 2)
        self.assertEqual(io_stats(self.sample(True), 'audit')['end']['checked_bytes'], 32)

    def test_partition_mapped_native_and_checked_reads(self):
        text = self.sample(True).replace('audit=true', 'audit=false mapped=true')
        text = text.replace('mapped=4', 'mapped=2').replace('released=4', 'released=2')
        text = text.replace('reads_checked=8 checked_bytes=32 position_checks=12',
                            'reads_checked=2 checked_bytes=8 position_checks=5')
        text += ('[I] FILES_READ served=2 bytes=8 advance_us=1 retired=0 native_reads=4 '
                 'native_bytes=16 native_seeks=1 warmup=2\n')
        result = io_stats(text, 'mapped')
        self.assertEqual(result['delivery']['served'], 2)
        for old, new in [('native_reads=4', 'native_reads=3'), ('native_bytes=16', 'native_bytes=17'),
                         ('warmup=2', 'warmup=3'), ('native_seeks=1', 'native_seeks=2'),
                         ('retired=0', 'retired=1'), ('served=2', 'served=0')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                io_stats(text.replace(old, new), 'mapped')

    def test_reject_incomplete_or_different_streams(self):
        for old, new in [('phase=0', 'phase=1'), ('restored=true', 'restored=false'),
                         ('released=4', 'released=3'), ('mapped=4', 'mapped=3'),
                         ('remaining=2', 'remaining=3'), ('reused=0', 'reused=1'),
                         ('reads_checked=8', 'reads_checked=7'), ('checked_bytes=32', 'checked_bytes=33'),
                         ('position_checks=12', 'position_checks=11'), ('faults=0', 'faults=1'),
                         ('different=0', 'different=1'), ('dropped=0', 'dropped=1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                io_stats(self.sample(True).replace(old, new), 'audit')
        for mode in ('native', 'control'):
            with self.assertRaises(ValueError):
                io_stats(self.sample(True), mode)
        with self.assertRaises(ValueError):
            io_stats(self.sample(False).replace('map_us=0', 'map_us=1'), 'native')
