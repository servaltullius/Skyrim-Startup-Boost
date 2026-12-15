from datetime import datetime, timedelta, timezone
import unittest

from startup.suite.compare_drs import drs, launcher, contrasts, ORDER


def trace(enabled):
    out = []
    for stage in ('postpost', 'input', 'before', 'drained', 'menu', 'save'):
        on = int(enabled)
        made = int(enabled and stage != 'postpost')
        active = int(enabled and stage in ('postpost', 'input', 'before'))
        out.append(f'] DRS_STUDY stage={stage} requested={on} installed={on} active={active} '
                   f'creates={made*4} reused={made*3} fallback=0 loads={made*3} hits={made*2} '
                   f'real={made} loadNs={made*90} destroys={made*2} deferred={made*2} '
                   f'mutations=0 refs={made*2} shared={made} pinned={on}')
    return '\n'.join(out)


class DrsTrialTests(unittest.TestCase):
    def test_switch_and_retained_handles(self):
        self.assertEqual(drs(trace(True), True)['save']['refs'], 2)
        self.assertEqual(drs(trace(False), False)['save']['refs'], 0)
        with self.assertRaises(ValueError):
            drs(trace(False), True)
        with self.assertRaises(ValueError):
            drs(trace(False).replace('loads=0', 'loads=1'), False)

    def test_last_holder_and_private_fallback_after_shutdown(self):
        rows = trace(True).splitlines()
        rows[-1] = rows[-1].replace('refs=2 shared=1 pinned=1', 'refs=0 shared=0 pinned=0')
        rows[-1] = rows[-1].replace('destroys=2 deferred=2', 'destroys=5 deferred=3')
        rows[-1] = rows[-1].replace('creates=4 reused=3 fallback=0', 'creates=5 reused=3 fallback=1')
        self.assertEqual(drs('\n'.join(rows), True)['save']['refs'], 0)

    def test_reject_unaccounted_reuse_and_mutation(self):
        for old, new in [('stage=menu', 'stage=drained'), ('hits=2', 'hits=1'),
                         ('mutations=0', 'mutations=1'), ('installed=1', 'installed=0'),
                         ('refs=2', 'refs=1'), ('shared=1', 'shared=0'), ('loadNs=90', 'loadNs=0'),
                         ('active=1', 'active=0'), ('fallback=0', 'fallback=1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                drs(trace(True).replace(old, new), True)
        with self.assertRaises(ValueError):
            drs(trace(True)+'\n'+trace(True), True)

    def test_launcher_utc_crosses_midnight(self):
        start = datetime(2026, 1, 1, 8, 59, 58, tzinfo=timezone(timedelta(hours=9)))
        text = ('[2025-12-31 23:59:58.100 I] starting Mod Organizer version 2\n'
                '[2025-12-31 23:59:59.100 I] using game plugin\n'
                '[2026-01-01 00:00:00.100 I] [RootBuilder] Generating root mod build data.\n'
                '[2026-01-01 00:00:02.100 I] [RootBuilder] Build complete!\n')
        self.assertEqual(launcher(text, start, start+timedelta(seconds=6))['root_build'], 2)
        with self.assertRaises(ValueError):
            launcher(text, start, start+timedelta(seconds=3))

    def test_off_minus_on_is_consistent_in_both_orders(self):
        def row(off):
            # Identical game clocks apart from the device interval.
            return dict(phases=dict(mo_to_game=12, game_to_input=20+off, input_to_data=22, data_to_ready=24),
                        spans=dict(game_device=13, device_proxy=5+off, proxy_init3d=1.5, init3d_input=.5),
                        menu=78+off, game_menu=66+off, load=25)
        rows = {name: row(int(name.startswith('Off'))) for name in ORDER}
        result = contrasts(rows)
        for pair in result['pairs']:
            self.assertEqual(pair['off_minus_on_s']['menu'], 1)
            self.assertEqual(pair['off_minus_on_s']['device_proxy'], 1)
        rows[ORDER[0]]['menu'] += .1
        with self.assertRaises(ValueError):
            contrasts(rows)
