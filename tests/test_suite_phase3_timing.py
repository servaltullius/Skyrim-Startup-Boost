import unittest

from startup.suite.phase3_timing import shader_stats, split_delivery


def event(name, start_ms, duration_ms):
    return dict(plugin=name, utc_ns=start_ms*1_000_000, observed_ms=duration_ms,
                min_ms=max(0, duration_ms-1), max_ms=duration_ms+1, cpu_ms=0,
                same_read=duration_ms == 0)


class Phase3TimingTests(unittest.TestCase):
    def test_clip_first_and_separate_probe_time(self):
        rows = [event('early', 1000, 300), event('FCL', 1300, 200),
                event('batch', 1500, 0), event('OAR', 1500, 500)]
        data = split_delivery(rows, 1.305, 2.5, 2.1, {'OAR': .4})
        self.assertEqual(data['pre_fcl'], .305)
        self.assertEqual(data['listeners']['early']['remaining_ms'], 0)
        self.assertEqual(data['listeners']['FCL']['clipped_ms'], 195)
        self.assertTrue(data['listeners']['batch']['same_read'])
        self.assertEqual(data['listeners']['batch']['max_ms'], 1)
        self.assertEqual(data['listeners']['OAR']['remaining_ms'], 100)
        self.assertEqual(data['outside']['dispatch_to_closed'], .1)
        self.assertEqual(data['outside']['closed_to_probe'], .4)
        self.assertEqual(data['remaining'], .795)

    def test_reject_wrong_clock_or_nested_timer(self):
        rows = [event('A', 1000, 400), event('B', 1400, 100)]
        for changes in ({'plugin': 'A'}, {'utc_ns': 1390000000}, {'min_ms': 101},
                        {'max_ms': 94}, {'cpu_ms': -1}):
            with self.assertRaises(ValueError):
                split_delivery([rows[0], rows[1] | changes], 1, 2, 1.6, {})
        for timers in ({'unknown': 1}, {'B': .25}, {'A': -.1}):
            with self.assertRaises(ValueError):
                split_delivery(rows, 1, 2, 1.6, timers)
        with self.assertRaises(ValueError):
            split_delivery(rows, 1, 2, 1.4, {})

    def test_shader_drain_and_control(self):
        def trace(enabled):
            flag = str(enabled).lower()
            return ''.join(f'] PS_STUDY stage={stage} requested={flag} installed={flag} '
                           f'queued={queued if enabled else 0} compiled={compiled if enabled else 0} '
                           'failed=0 sync=0 backpressure=0 waits=0 syncQi=0 replay=0 enqueueNs=0 drainNs=0\n'
                           for stage, queued, compiled in [('postpost', 0, 0), ('input', 1, 1),
                                                           ('before', 90, 87), ('drained', 90, 90)])

        self.assertEqual(shader_stats(trace(False), False)['queued'], 0)
        self.assertEqual(shader_stats(trace(True), True)['compiled_before_drain'], 87)
        for old, new in [('compiled=90', 'compiled=89'), ('failed=0', 'failed=1'),
                         ('installed=true', 'installed=false'), ('waits=0', 'waits=1'),
                         ('compiled=87', 'compiled=91'), ('stage=input', 'stage=unknown')]:
            with self.assertRaises(ValueError):
                shader_stats(trace(True).replace(old, new), True)
        with self.assertRaises(ValueError):
            shader_stats(trace(True), False)
