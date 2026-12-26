from datetime import datetime
from pathlib import Path
import unittest
from unittest.mock import patch

from startup.suite.harness import installed, series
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

    def test_installed_and_candidate_streaks_stay_separate(self):
        trials = [Path(f"T{i:03d}") for i in range(41, 48)]
        modes = ["rdf-full"] * 3 + ["installed"] * 4
        for mode, expected in (("rdf-full", (3, 0)), ("installed", (4, 4))):
            rows = [dict(mode=m, valid=True, group=m, world="world", under60=True) for m in modes]
            with patch.object(series, "unaccelerated_oar", return_value=True), \
                    patch.object(series, "playthrough", return_value="same"):
                for _ in range(2):
                    series.qualify(trials, rows, "T041", mode)
                    self.assertEqual(series.evaluate(rows), expected)
        with self.assertRaises(ValueError):
            series.qualify(trials, rows, "T041", "candidate")

    def test_installed_playthrough_uses_the_same_checks(self):
        self.records["plan"]["mode"] = "installed"
        self.assertEqual(self.replay()[1], self.world)
        with patch.dict(self.records["exit"], code=1), self.assertRaises(ValueError):
            self.replay()
        self.records["plan"]["mode"] = "no-discovery"
        with self.assertRaises(ValueError):
            self.replay()

    def test_test7_full_requires_all_profile_outcomes_once(self):
        lines = [
            "SUITE_INIT1 disabled=0 pid=7 modules=27",
            "Schedule1 fast=1 armed=1 rank=1 error=0 started=1 done=1",
            "THFAST_DATA1 armed=1 cached=76", "CHILDEND1 4 3",
            "Placement1 fast=1 err=0", "InitWait1 fast=1 guard=1 errors=0",
            "D3DEND1 hits=120 failed=0 rejected=0", "FONTEND1 armed=1 error=0 audit=0 fontsHit=22",
            "VMSYNC_DATA1 armed=1 submitted=2 addFailed=0", "IniLearn1 learned=2 used=2 different=0",
            "KID_INDEX installed=true audit=false", "CNO_DONE skipped_waits=1 disable=0",
            "KID_DONE missed=0 fallback=0 disable=0", "FCL_DONE joined=1 disable=0",
            "PIXEND1 false 0", "GRAPHICS_END queued=11 compiled=11 failed=0",
            "BSA_RESULT parsed=5 cancelled=false error=false complete=true", "RDF_RESULT calls=5",
            "OAR_NAMES_RESULT fallback=0 different=0 other=0 disable=0",
            "MODEX_CELL_RESULT different=0 other=0 disable=0", "PG_RULE_RESULT different=0 passed=0 disable=0",
            "IMAGE_RESULT ready=1 other=0 disable=0", "MENU_FACE_RESULT ready=1 different=0 other=0 disable=0",
            "LIVE_WALK_RESULT different=0 failed=0 restored=1", "StartupForms idle: mode",
            "OAR_PROJECTS skipped=absent_or_unsupported", "OAR_DISCOVERY skipped=absent_or_unsupported",
        ]
        suite = "\n".join("[1] [I] " + text for text in lines)
        loader = "[PluginFileMap] SUMMARY at kDataLoaded: on, files mapped 42 MISMATCHES 0, pageErrors 0, iatTamper 0,"
        installed.full_profile_result(suite, loader)
        for text in lines:
            for log in (suite.replace(text, ""), suite + "\n[1] [I] " + text):
                with self.subTest(text), self.assertRaises(ValueError):
                    installed.full_profile_result(log, loader)
        for bad in ("", loader + "\n" + loader, loader.replace("on,", "off,"), loader.replace("pageErrors 0", "pageErrors 1")):
            with self.assertRaises(ValueError):
                installed.full_profile_result(suite, bad)
        for bad in ("hits=0", "compiled=10", "error=1"):
            with self.assertRaises(ValueError):
                installed.full_profile_result(suite.replace({"hits=0": "hits=120", "compiled=10": "compiled=11",
                                                            "error=1": "error=0"}[bad], bad), loader)

    def test_installed_launch_needs_its_own_complete_logs(self):
        from startup.suite.harness import compat
        begin = datetime(2026, 12, 20, 23, 59, 50)
        live = {"ActiveStartupSuite.dll": "live"}
        records = dict(plan=dict(suite=live), layout=dict(suite=live), session=dict(gameProcessId=7),
                       game=dict(time=begin.timestamp()), timing=dict(ready_at=begin.timestamp() + 50))
        loader = "[23:59:51.000] loader started"
        head = "[00:00:01.000] [1] [I] SUITE_INIT1 disabled=0 pid=7 modules=27\n"
        body = "\n".join(f"[00:00:02.000] [1] [I] SUITE_COMPAT feature={name} route={route} "
                         "image=00000001-00000001 state=active reason=applied checked=1 used=1 different=0"
                         for name, route in compat.ROUTES.items())
        probe = ("\n[I] RDF_PROBE installed=1 audit=false\nRDF_RESULT calls=2 hits=1 released=1 missing=1 empty=0 "
                 "other=0 different=0 invalid=0 paths=" + "a"*16 + " decisions=" + "b"*16)
        menu = "\n[00:00:30.000] [1] [I] SUITE_MENU1 pid=7"
        good = head + body + probe + menu
        # Legacy fixtures may omit Test 7 data. The same evidence must not
        # qualify when labelled as installed Full, including button launches.
        test7 = installed.FULL_PAIRS[installed.FULL1232]
        with patch.dict(records["plan"], suite=test7), patch.dict(records["layout"], suite=test7), \
                patch.object(series, "read", side_effect=lambda p: records[p.stem]), \
                patch.object(Path, "read_text", side_effect=[good, loader]), \
                self.assertRaisesRegex(ValueError, "invalid Full result ActiveStartup"):
            series.installed_result(Path("runs/T358"))
        native = good.replace("state=active reason=applied checked=1 used=1",
                              "state=native reason=unsupported checked=0 used=0", 1)
        for name, suite, loading, change, ok in (
                ("complete", good, loader, {}, True),
                ("no model check", head + body + menu, loader, {}, False),
                ("no accelerations", head + probe + menu, loader, {}, False),
                ("inactive acceleration", native, loader, {}, False),
                ("other game", good.replace("pid=7", "pid=8"), loader, {}, False),
                ("earlier loader log", good, "[23:56:20.000] loader started", {}, False),
                ("later suite log", good.replace("[00:00:01.000]", "[00:03:01.000]"), loader, {}, False),
                ("other files", good, loader, {"suite": "older"}, False)):
            texts = {"ActiveStartupSuite": suite, "ActiveStartupSuite.Loader": loading}
            with self.subTest(name), patch.dict(records["plan"], change), \
                    patch.object(series, "read", side_effect=lambda p: records[p.stem]), \
                    patch.object(Path, "read_text", autospec=True, side_effect=lambda p, **_: texts[p.stem]), \
                    patch("startup.oar.hash_inputs.replay", return_value={}), \
                    patch.object(series, "read_ahead") as ahead:
                if ok:
                    series.installed_result(Path("runs/T186"))
                    ahead.assert_called_once()
                else:
                    with self.assertRaises(ValueError):
                        series.installed_result(Path("runs/T186"))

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

    def test_launcher_trial_never_counts_as_the_installation(self):
        files = {"starting": dict(diagnostic=False), "timing": dict(mo_to_ready_sec=50), "complete": {}, "launcher": {}}
        with patch.object(series, "read", side_effect=lambda p: files[p.stem]), \
                patch.object(Path, "exists", autospec=True, side_effect=lambda p: p.stem in files), \
                patch.object(Path, "is_file", autospec=True, side_effect=lambda p: p.stem in files):
            row = series.attempt(Path("T227"))
        self.assertEqual((row["mode"], row["valid"], row["under60"]), ("launcher-trial", False, False))

    def test_report_never_certifies_without_reference(self):
        with patch.object(Path, "iterdir", return_value=[]), \
                patch.object(series, "evaluate", side_effect=AssertionError("no reference")), patch("builtins.print"):
            series.report(Path("runs"))
