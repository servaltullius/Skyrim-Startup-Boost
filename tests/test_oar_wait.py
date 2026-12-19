import json
import tempfile
import unittest
from pathlib import Path

from startup.suite.harness.oar_wait import disk_range, recorded_window, replay, snapshot_range, worker_observations


def timing():
    return {"suite_init": "23:59:59.000", "since_game_ms": {"suite_init": 50, "suite_menu": 6000},
            "oar": {"cache_start": "23:59:59.500", "replacers_start": "00:00:00.200",
                    "cache_wait": "00:00:00.201", "cache_done": "00:00:03.500",
                    "cache_elapsed_ms": 4000, "cache_wait_to_done_ms": 3299},
            "pglite": {"file_map_ms": 3100, "environment_wait_ms": 0},
            "stages": {"data_menu": 3.6}}


def sample(at, cpu, *, tid=87, io=0):
    job = dict(tid=tid, base=11 if at < 1.251 else 15, io_priority=io, io_pending=True)
    return dict(at=at, jobs=dict(oar_cache=cpu), threads=dict(jobs=dict(oar_cache=job)))


class CacheWait(unittest.TestCase):
    def test_disk_delta_is_not_process_io_and_does_not_bridge_gaps(self):
        def row(t, n):
            return dict(at=t, threads=dict(process=dict(hard_faults=n, read_bytes=3*n)),
                        disk=dict(G=dict(bytes=20*n, reads=2*n)))
        rows = [row(.1, 5), row(.6, 7), row(2.6, 100), row(3.6, 101), row(4., 500)]
        self.assertEqual(disk_range(rows, 100, 4000, "G"), dict(
            sampled_s=1.5, game_hard_faults=3, game_read_bytes=9, disk_bytes=60, disk_reads=6))
        self.assertIsNone(disk_range(rows, 100, 4000, "missing"))
        self.assertIsNone(disk_range([row(.1, 2), dict(at=.2), row(.5, 7)], 0, 700, "G"))
        with self.assertRaises(ValueError):
            disk_range([row(.1, 8), row(.9, 5)], 0, 1000, "G")

    def test_across_midnight(self):
        metrics = timing()
        self.assertEqual(recorded_window(metrics), (550, 1250, 1251, 4550))
        metrics["oar"].update(cache_wait=None, cache_wait_to_done_ms=None)
        with self.assertRaises(ValueError):
            recorded_window(metrics)
        metrics["oar"]["replacers_start"] = "00:00:04.100"
        self.assertEqual(recorded_window(metrics), (550, 5150, None, 4550))

    def test_thread_absence_and_reuse_are_distinct_from_no_sample(self):
        rows = [sample(.1, None), sample(.8, .1), sample(.95, None),
                dict(at=1.05, jobs={}), sample(1.2, None), sample(1.6, 0)]
        result = worker_observations(rows, 550, 1000)
        self.assertEqual(result, dict(last_before_ms=50, first_after_ms=200,
                                      missing_before=1, present_after=1, observed_after=2))
        self.assertIsNone(worker_observations(rows[:3], 550, 1000)["first_after_ms"])

    def test_marker_order(self):
        for key, bad in (("cache_wait", "00:00:00.199"), ("cache_wait_to_done_ms", 3),
                         ("cache_start", None), ("cache_done", "01:01:00.000")):
            metrics = timing()
            metrics["oar"][key] = bad
            with self.subTest(key=key), self.assertRaises(ValueError):
                recorded_window(metrics)

    def test_gaps_and_missing_data(self):
        rows = [sample(1.0, 1.), sample(1.3, 1.25), sample(3., 2.),
                sample(3.3, None), sample(4., 3.), sample(4.25, 3.125)]
        del rows[2]["threads"]["jobs"]["oar_cache"]["io_pending"]
        del rows[4]["threads"]["jobs"]["oar_cache"]["io_priority"]
        stats = snapshot_range(rows, 1000, 4250, 87)
        self.assertEqual((stats["samples"], stats["pending_known"], stats["readings"]), (4, 3, 3))
        self.assertEqual((stats["cpu_s"], stats["sampled_s"]), (0.25, 0.3))

    def test_bad_worker(self):
        for nxt in [sample(2., 2., tid=88), sample(1., 1.), sample(2., .75), sample(2., float("nan"))]:
            with self.assertRaises(ValueError):
                snapshot_range([sample(1., 1.), nxt], 0, 3000, 87)

    def test_verified_priority_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir()
            log = root / "logs/OpenAnimationReplacer.log"
            prefix = ("[23:59:59.500] [87] [I] Starting directory cache...\n"
                      "[00:00:03.500] [87] [I] Directory cache complete: 21 directories\n")
            log.write_text(prefix, encoding="utf-8")
            rows = [sample(1., .1), sample(1.3, .12), sample(1.8, .2),
                    sample(2.2, .5, io=2), sample(3., .8, io=2)]
            change = dict(applied=True, action_at=102., tid=87, pid=446, rc=0)
            for name, value in [("metrics", timing()), ("work", rows), ("io-study", change),
                                ("game", {"time": 100.}), ("session", {"gameProcessId": 446})]:
                (root / (name + ".json")).write_text(json.dumps(value), encoding="utf-8")
            result = replay(root)
            self.assertEqual(result["wait_ms"], 3299)
            self.assertEqual(result["joined"]["io"], [0, 2])
            self.assertEqual(result["before"]["cpu_s"], .08)
            self.assertEqual(result["after"]["cpu_s"], .3)
            for wrong in [dict(action_at=1030.), dict(tid=7), dict(pid=8), dict(rc=2)]:
                (root / "io-study.json").write_text(json.dumps(change | wrong), encoding="utf-8")
                with self.assertRaises(ValueError):
                    replay(root)
            (root / "io-study.json").unlink()
            self.assertNotIn("after", replay(root))
            for wrong in [prefix + prefix, prefix.replace("[87]", "[99]", 1),
                          prefix.replace("03.500", "03.600")]:
                log.write_text(wrong, encoding="utf-8")
                with self.assertRaises(ValueError):
                    replay(root)
