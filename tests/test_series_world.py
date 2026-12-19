from pathlib import Path
import unittest
from unittest.mock import patch

from startup.suite.harness import series
from startup.suite.harness.installed import MISSING


class FullPlaythrough(unittest.TestCase):
    def setUp(self):
        self.world = {k: [2, "b"*64] for k in ("inventory", "quests", "player", "mcm", "skyui", "difficulty")}
        self.records = dict(
            plan=dict(mode="rdf-full", pair={".ess": "save", ".skse": "companion"}),
            session=dict(profile="Boost QA T041", mo2ProcessId=1, gameProcessId=2),
            launch=dict(mo=1, pid=1), game=dict(time=10),
            timing=dict(ready_at=60, mo_to_ready_sec=59, mo_to_game_sec=9, game_to_ready_sec=50),
            readiness=dict(atMainMenu=True, controlsReady=True, inputReady=True, inputTool="sps_input",
                           messageBoxOpen=False, openMenus=["Main Menu"]),
            checked=dict(menu_only=False, time=130), load=dict(cell="0x000165A3", first_load_sec=20,
                                                              after_confirmation=18),
            loading=dict(at=63), confirmation=dict(missing=sorted(MISSING), button=0, time=65),
            released=dict(time=150), exit=dict(pid=2, code=0), world=self.world,
            **{"saves-before": {"files": {"one": 1}}, "saves-restored": {"files": {"one": 1}}})

    def replay(self, extra=()):
        with patch.object(series, "read", side_effect=lambda p: self.records[p.stem]), \
                patch.object(Path, "exists", autospec=True, side_effect=lambda p: p.stem in extra), \
                patch.object(Path, "is_file", autospec=True, side_effect=lambda p: p.stem in self.records):
            return series.playthrough(Path("T041"))

    def test_with_and_without_warning(self):
        self.assertEqual(self.replay()[1], self.world)
        del self.records["confirmation"]
        with self.assertRaises(ValueError):
            self.replay()
        self.records["load"]["after_confirmation"] = None
        self.assertEqual(self.replay()[1], self.world)

    def test_reject_wrong_session_timing_warning_or_restore(self):
        for key, change in [
            ("session", dict(profile="Other")), ("exit", dict(pid=3)), ("exit", dict(code=1)),
            ("timing", dict(mo_to_ready_sec=58)), ("load", dict(cell="0x00000001")),
            ("readiness", dict(openMenus=["Main Menu", "Loading Menu"])),
            ("readiness", dict(controlsReady=False)), ("readiness", dict(messageBoxOpen=True)),
            ("confirmation", dict(missing=["unexpected.esp"])), ("confirmation", dict(button=1)),
            ("saves-restored", dict(files={})), ("world", dict(extra=[0, "a"*64]))]:
            with self.subTest(key=key, change=change), patch.dict(self.records[key], change), self.assertRaises(ValueError):
                self.replay()
        with self.assertRaises(ValueError):
            self.replay(["hkx-study"])

    def test_mismatched_world_breaks_streak(self):
        trials = [Path(f"T{i:03d}") for i in range(41, 47)]
        rows = [dict(mode="rdf-full", valid=True, group="same", world="world", under60=True) for _ in trials]
        with patch.object(series, "unaccelerated_oar", return_value=False), self.assertRaises(ValueError):
            series.qualify(trials, rows, "T041")
        with patch.object(series, "unaccelerated_oar", return_value=True), \
                patch.object(series, "playthrough", side_effect=lambda d: ("save", d.name != "T044")):
            series.qualify(trials, rows, "T041")
        self.assertEqual(series.evaluate(rows), (3, 2))
        self.assertEqual(rows[3]["mode"], "save-or-world-mismatch")
        with self.assertRaises(ValueError):
            series.qualify(trials, rows, "T099")

    def test_reference_excludes_oar_acceleration(self):
        log = "OAR_PROJECTS skipped=absent_or_unsupported"
        for flag, marker, ok in ((None, "", True), ("off", "", True), ("on", "", False),
                                 (None, "OAR_REFRESH installed=1", False), (None, "OAR_NAMES_SCAN installed=1", False)):
            with patch.object(series, "read", return_value={"name_scan": flag}), \
                    patch.object(Path, "read_text", return_value=log + "\n" + marker):
                self.assertEqual(series.unaccelerated_oar(Path("T041")), ok)

    def test_invalid_history_is_not_removed_or_merged(self):
        with patch.object(series, "attempt", side_effect=ValueError("old schema")):
            failed = series.replay_attempt(Path("T022"))
        self.assertFalse(failed["valid"])
        self.assertEqual(failed["id"], "T022")
        row = dict(valid=True, under60=True, group="G", world="W")
        self.assertEqual(series.evaluate([row, row, failed, row, row, row]), (3, 3))

    def test_report_never_certifies_without_reference(self):
        with patch.object(Path, "iterdir", return_value=[]), \
                patch.object(series, "evaluate", side_effect=AssertionError("no reference")), patch("builtins.print"):
            series.report(Path("runs"))
