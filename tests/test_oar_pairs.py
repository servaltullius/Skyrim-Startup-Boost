"""Tests for rechecking a diagnostic pair without crediting an OAR cache wait."""
import unittest

from startup.suite.harness.oar_pairs import compare, projects


class OarPairs(unittest.TestCase):
    def test_project_timers_exclude_directory_wait(self):
        log = ("]   Parsing: 42000ms\n"
               "]   Parsing: 800ms\n]   Updating animations in submods: 50ms\n"
               "]   Parsing: 330ms\n]   Updating animations in submods: 80ms\n")
        self.assertEqual(projects(log, [42101, 850, 410]),
                         {"project_ms": 1260, "parsing_ms": 1130, "update_ms": 130})
        for text, totals in [(log, None), (log + "]   Parsing: 0ms\n", [42101, 850, 410]),
                             (log, [42101, 900, 360])]:
            with self.assertRaises(ValueError):
                projects(text, totals)

    def test_both_pairs_require_same_inputs_and_low_load(self):
        rows = [dict(tag=f"T{i:03}", mode=m, audit="T043", stock="T042", start=i,
                     launch_cpu=1.5, menu_cpu=2, menu_sec=94-i/10, project_ms=ms,
                     parsing_ms=ms-2500, update_ms=2500)
                for i, (m, ms) in enumerate(zip(["off", "on", "on", "off"],
                                                 [6500, 5500, 5300, 6800]), 44)]
        report = compare(rows)
        self.assertTrue(report["both_at_least_1s"])
        self.assertEqual(report["pairs"][1]["improvement"]["project_ms"], 1500)
        self.assertEqual(report["pairs"][1]["improvement"]["menu_sec"], -.1)
        inverse = [dict(row, mode="on" if row["mode"] == "off" else "off",
                        project_ms=ms, menu_cpu=2.3)
                   for row, ms in zip(rows, [5500, 6500, 6700, 5200])]
        checked = compare(inverse)
        self.assertEqual(checked["pairs"][0]["off"], "T045")
        self.assertEqual(checked["pairs"][1]["improvement"]["project_ms"], 1500)
        self.assertFalse(checked["both_at_least_1s"])
        self.assertTrue(checked["stable_control_gain"])
        for change in [dict(project_ms=6701), dict(launch_cpu=2.01), dict(project_ms=6100)]:
            self.assertFalse(compare([*inverse[:2], {**inverse[2], **change}, inverse[3]])["stable_control_gain"])
        for bad in [dict(tag="T045"), dict(stock="T040"), dict(audit="T040"), dict(mode="on"), dict(start=45)]:
            with self.assertRaises(ValueError):
                compare([{**rows[0], **bad}, *rows[1:]])
        for change in [dict(launch_cpu=2.01), dict(menu_cpu=2.01), dict(project_ms=6499)]:
            self.assertFalse(compare([{**rows[0], **change}, *rows[1:]])["both_at_least_1s"])
