from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from startup.stacks.phase3_loader import GAME, FSS, device, pool_callers, summarize


def row(*ids, loader=True, t=0):
    return t, loader, [(GAME, x, i) if not isinstance(x, tuple) else x for i, x in enumerate(ids)]


class LoaderWindows(unittest.TestCase):
    def test_vm_overlap_and_partial_ancestry(self):
        items = [row(69201, 14711, 24971, 13690, 13763), row(14711, 24971, 13690, t=.4),
                 row(14711, loader=False), row(53566, 104183, 13763, t=.5), row(14350, 14602, 13763, t=.99)]
        data = summarize(items, {}, 1)
        self.assertEqual(data['samples'], 4)
        self.assertEqual(data['vm'], {'other_threads': 1, 'loader': 2, 'quest': 2})
        self.assertEqual(data['vm_lookup_overlap'], 1)
        self.assertEqual(data['missing_parent'], 1)
        self.assertEqual(data['paths']['13690']['exclusive'], {'insensitive': 1, 'vm_task': 1})
        self.assertEqual(data['paths']['13763_other']['exclusive'], {'clear_bound': 1, '14350': 1})
        self.assertEqual(data['callers_14350'], {'14602': 1})
        self.assertEqual(data['lookup_targets'], {'24971': 1})
        self.assertEqual([sum(v.values()) for v in data['quarters']], [1, 1, 1, 1])

    def test_redirect_requires_matching_adjacent_frame(self):
        callers = pool_callers([row(69175, 777)])
        dll = (FSS, None, 0)
        items = [row(dll, 777, 13690), row(dll, ('other', None, 0), (GAME, 777, 1), 13690),
                 row(dll, (GAME, 777, 5), 13690), row(dll, 777, 69175, 13690)]
        data = summarize(items, callers, 1)
        self.assertEqual(data['paths']['13690']['exclusive'], {'redirected_exact': 1, FSS: 2, 'exact': 1})
        with self.assertRaises(ValueError):
            pool_callers([row(69175, 777), row(69201, 777)])

    def test_repeated_and_unknown_frames_do_not_acquire_extra_samples(self):
        items = [row(69201, 69201, None, 13690, 13690, 13763), row(13690), row(13760)]
        data = summarize(items, {}, 1)
        self.assertEqual(data['targets_13690'], {'unknown': 2})
        self.assertEqual(data['inclusive'], {'insensitive': 1})
        self.assertEqual(data['paths']['other']['samples'], 1)

    def test_incomplete_window(self):
        for items in ([], [row(14711, loader=False)], [row(13690, t=-1)],
                      [row(13763, t=1)], [row()]):
            with self.assertRaises(ValueError):
                summarize(items, {}, 1)

    def test_device_excludes_workers_and_counts_each_call_chain_once(self):
        info = dict(stamp='2026-01-01T01:00:00', began='2026-01-01T01:00:01',
                    end='2026-01-01T01:00:09', pid=51)
        text = ('[01:00:02.000] [7 ] [I] Calling original D3D11CreateDeviceAndSwapChain\n'
                '[01:00:04.500] [7 ] [I] created proxy SwapChain : 800 x 600 Format: 28\n')
        stack = [('nvapi64_impl.dll', 1), ('nvapi64_impl.dll', 2), ('a.dll', 3), ('b.dll', 4)]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/'logs').mkdir()
            (folder/'logs/SkyrimUpscaler.log').write_text(text)
            with patch('startup.stacks.phase3_loader.sample_rows', return_value=[
                    (0, 7, stack), (1, 8, stack), (2, 7, [(GAME, 1)])]):
                result = device(folder, folder, False, info)
                self.assertEqual(result['seconds'], 2.5)
                self.assertEqual(result['samples'], 2)
                self.assertEqual(result['callers'], {'a.dll': 1})
                with self.assertRaises(ValueError):
                    device(folder, folder, False, info | {'end': '2026-01-01T01:00:03'})
