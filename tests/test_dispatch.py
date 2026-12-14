import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "startup"))
from dispatch.analyze import intervals, markers


class DispatchTest(unittest.TestCase):
    header = (
        b"plugin B.DLL (v2) loaded correctly (handle 2)\r\n"
        b"plugin A.dll (v1) loaded correctly (handle 1)\r\n"
        b"dispatch message (8) to plugin listeners\r\n"
    )
    first = b"sending message type 8 to plugin 1\r\n"
    nested = (
        b"dispatch message (0) to plugin listeners\r\n"
        b"sending message type 0 to plugin 2\r\ndispatched message.\r\n"
    )
    second = b"sending message type 8 to plugin 2\r\n"
    end = b"dispatched message.\r\n"
    raw = header + first + nested + second + end

    def observation(self):
        _, ends = markers(self.raw)
        chunks = [
            [len(self.header), 0, 1, None],
            [ends[0] - 1, 2, 3, 10],
            [ends[0], 10, 11, 10],
            [ends[1], 27, 31, 26],
            [ends[2], 31, 34, 26],
        ]
        return dict(
            pid=23,
            closed=True,
            tid=24,
            bytes=len(self.raw),
            origin=0,
            utc=18,
            drift_ns=0,
            sha256=hashlib.sha256(self.raw).hexdigest(),
            events=chunks,
        )

    def test_nested_and_split(self):
        a, b = intervals(self.raw + b"more", self.observation(), 23)
        self.assertEqual([a["plugin"], b["plugin"]], ["A.dll", "B.DLL"])
        self.assertEqual(
            [a[k] for k in ["observed_ms", "cpu_ms", "min_ms", "max_ms"]],
            [20 / 1e6, 16 / 1e6, 16 / 1e6, 21 / 1e6],
        )
        self.assertEqual(b["cpu_ms"], 0)

    def test_grouped_lines_are_not_zero_cost(self):
        from dispatch.analyze import ranking

        obs = self.observation()
        del obs["events"][2]
        rows = intervals(self.raw, obs, 23)
        self.assertTrue(rows[0]["same_read"])
        table = ranking([rows] * 3)
        item = next(x for x in table if x["plugin"] == "A.dll")
        self.assertIsNone(item["median_ms"])
        self.assertIsNone(item["run1_ms"])
        self.assertGreater(item["median_upper_ms"], 0)
        with self.assertRaises(ValueError):
            ranking([rows, rows, list(reversed(rows))])

    def test_corruption_and_pid_changes(self):
        for k, v in [("pid", 22), ("tid", 0), ("closed", False), ("drift_ns", 50000000), ("sha256", "x")]:
            with self.subTest(key=k), self.assertRaises(ValueError):
                intervals(self.raw, dict(self.observation(), **{k: v}), 23)
        obs = self.observation()
        obs["events"][-1][-1] = 2
        with self.assertRaises(ValueError):
            intervals(self.raw, obs, 23)

    def test_missing_and_matched_recipient(self):
        for bad in [
            self.raw[:-1],
            self.raw + self.raw,
            self.raw.replace(self.first, self.second),
            self.raw.replace(b"B.DLL", b"B"),
            self.raw.replace(self.first, b"") + self.header,
        ]:
            with self.assertRaises(ValueError):
                markers(bad)


class WindowTests(unittest.TestCase):
    def test_exclude_straddling_bins_and_other_threads(self):
        from dispatch.analyze import cpu_windows

        rows = [
            dict(plugin=n, utc_ns=t)
            for n, t in [
                ("Cell.dll", 2500000000),
                ("SkyrimStartupProfile.dll", 5000000000),
                ("End.dll", 5001000000),
            ]
        ]
        bins = {
            (1, 10, 7, "x", 1): 4,
            (2, 10, 7, "x", 1): 8,
            (1, 7, 7, "y", 1): 5,
            (1, 7, 3, "wrong", 1): 9,
            (1, 9, 7, "late", 1): 2,
        }
        result = cpu_windows(bins, 7, rows)
        self.assertEqual(result["intervals"]["Cell.dll"]["modules"], {"y": 5})
        bins[(2, 8, 7, "wrong", 1)] = 1
        with self.assertRaises(ValueError):
            cpu_windows(bins, 7, rows)
