from datetime import datetime, timedelta, timezone
import unittest

from startup.kid.profile_distribution import KID, count, window


class DistributionProfile(unittest.TestCase):
    zone = timezone(timedelta(hours=9))

    def setUp(self):
        self.begin = datetime(2026, 12, 18, 23, 59, 59, tzinfo=self.zone).timestamp()
        ns = int(self.begin) * 1_000_000_000
        self.events = [
            dict(plugin="previous", utc_ns=ns),
            dict(plugin=KID.upper(), utc_ns=ns, same_read=False, observed_ms=2000),
            dict(plugin="next", utc_ns=ns + 2_000_000_000),
        ]
        self.log = ["[23:59:59:600] Form lookup took 500122μs / 500ms",
                    "[00:00:00:100] Distribution took 500111μs / 500ms"]

    def test_shared_poll_midnight(self):
        start, end = window(self.events, self.log, self.zone)
        self.assertAlmostEqual(end, self.begin + 1.1)
        self.assertAlmostEqual(end - start, .500111, places=6)

    def test_bad_timers(self):
        a, b = self.log
        for lines in ([a], [b, a], [a, b, b], [a, b.replace("500ms", "501ms")],
                      [a, b.replace(":100]", ":121]")], [a, b.replace(":100]", ":000]")],
                      [a, b.replace("00:00:00", "00:00:01")]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                window(self.events, lines, self.zone)

    def test_invalid_delivery(self):
        prev, kid, after = self.events
        for events in ([kid], [prev, kid, kid, after], [prev, after],
                       [prev, dict(kid, same_read=True), after], [prev, dict(kid, observed_ms=2010), after]):
            with self.subTest(events=events), self.assertRaises(ValueError):
                window(events, self.log, self.zone)

    def test_per_sample_attribution(self):
        game, kid, unknown = ("skyrimse.exe", 4), (KID, 2), ("ntdll.dll", 9)
        samples = [(0, 1, [kid]), (1, 2, [game, kid, kid]), (1.2, 2, [unknown]),
                   (1.4, 1, [unknown]), (1.8, 1, [kid]), (2, 2, [kid])]
        result = count(samples, 1, 1, 2)
        self.assertEqual(result["confirmed"], 2)
        self.assertEqual(result["leaves"], {game[0]: 1, KID: 1})
        self.assertEqual(result["unassigned"], {"loader": 1, "other": 1})
        self.assertEqual({r["tid"]: r["last_ms"] for r in result["threads"]}, {1: 800, 2: 0})
        with self.assertRaises(ValueError):
            count(samples, 1, 1.1, 1.6)
