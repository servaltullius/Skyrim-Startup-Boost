import hashlib
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory

from startup.suite.harness import installed_guard as guard
from startup.suite.harness import compat, installed, mo2_ui, series

BEFORE = (b"[General]\r\nselected_profile=@ByteArray(Original)\r\ngameName=Skyrim Special Edition\r\n\r\n"
          b"[PluginPersistance]\r\nBethesda%20Plugin%20Manager\\plugin_list_scroll=854\r\n"
          b"EndorseAll\\launchCount=9\r\nFOMOD%20Scanner\\enabled=true\r\n\r\n"
          b"[Settings]\r\nfilter_regex=false\r\nlog_level=2\r\n\r\n"
          b"[Widgets]\r\nMainWindow_tabWidget_index=0\r\n\r\n"
          b"[Geometry]\r\nMainWindow_geometry=@ByteArray(abc)\r\n")
# What a closed window leaves: the trial profile, one launch and its own layout.
CLOSED = (BEFORE.replace(b"(Original)", b"(Trial)").replace(b"=9", b"=10")
          .replace(b"scroll=854", b"scroll=12").replace(b"filter_regex=false", b"filter_regex=true")
          .replace(b"index=0", b"index=2").replace(b"(abc)", b"(xyz)"))


def accepted(after):
    return guard.normal_ini(BEFORE, mo2_ui.without_ui_state(BEFORE, after), "Original", "Trial")


class WindowStateTest(unittest.TestCase):
    def test_loader_window_checks_actual_cpu_and_both_sample_counts(self):
        log = "\n".join((
            "[I] SUITE_INIT1 disabled=0 pid=7 modules=27",
            "[I] LoaderWindow1 pid=7 tid=8 earlier=10 recent=15 oldidle=970 newidle=1000 selected=15",
            "[I] Schedule1 pid=7 main=6 tid=8 before=15 after=15 timing=1 done=1 error=0 choice=15",
            "[I] Placement1 pid=7 main=6 tid=8 before=65535 restored=65535 workerbefore=65535 second=15 "
            "loadercpu=15 workertarget=32768 duringworker=32768 loadermask=32768 workererr=0",
            "[I] OAR_REFRESH_LONG supported=1 eligible=1303139 checked=9170",
            "[I] OAR_REFRESH_RESULT visits=10174411 eligible=10163165 checked=47859 different=0 other=0 disable=0"))
        installed.loader_window_result(log)
        installed.loader_window_result(log.replace("earlier=10 recent=15 oldidle=970",
                                                  "earlier=15 recent=10 oldidle=980"))
        for old, new in (("pid=7", "pid=9"), ("tid=8", "tid=7"), ("loadermask=32768", "loadermask=1"),
                         ("after=15", "after=16"), ("oldidle=970", "oldidle=999"),
                         ("checked=9170", "checked=9169"), ("checked=47859", "checked=47858"),
                         ("different=0", "different=1"), ("LoaderWindow1", "Other")):
            with self.assertRaises(ValueError):
                installed.loader_window_result(log.replace(old, new, 1))
        with self.assertRaises(ValueError):
            installed.loader_window_result(log + "\n" + log)

    def test_local_menu_fonts_require_matching_owner_requests_and_undo(self):
        prefix = "[11   ] [I] "
        route = prefix + "MENU_FACE_ROUTE local=1 restored=1"
        log = "\n".join((prefix + "SUITE_INIT1 disabled=0",
                         prefix + "MENU_FACES installed=1 audit=false tid=11", route,
                         prefix + "MENU_FACE_SOURCES repacked=0 waitMs=0",
                         prefix + "MENU_FACE_RESULT ready=1 visits=16 eligible=7 used=6 checked=1 different=0 "
                         "glyphs=49517 mask=127 sequence=b36633e703a80ad7 other=0 disable=0"))
        installed.menu_route_result(log)
        for local, relay in ((1, 0), (0, 1), (1, 1), (0, 0)):
            altered = log.replace(route, prefix + f"MENU_FACE_ROUTE local={local} restored=1 relay={relay}")
            if local != relay:
                installed.menu_route_result(altered, relay_build=True)
            else:
                with self.assertRaises(ValueError):
                    installed.menu_route_result(altered, relay_build=True)
            with self.assertRaises(ValueError):
                installed.menu_route_result(altered)
        with self.assertRaises(ValueError):
            installed.menu_route_result(log, relay_build=True)
        for bad in (log.replace(route, ""), log + "\n" + route, log.replace("local=1", "local=0"),
                    log.replace("restored=1", "restored=0"), log.replace(route, route.replace("11", "19")),
                    log.replace("glyphs=49517", "glyphs=49516"), log.replace("b366", "b367"),
                    log.replace("disable=0", "disable=7"), log.replace(route, "") + "\n" + route):
            with self.assertRaisesRegex(ValueError, "Unverified menu font"):
                installed.image_result(bad, False, dll=installed.QHD_FONTS_DLL)

    def test_workload_counts_bursts_only_during_the_timed_launch(self):
        def sample(t, *, compiler=False, wsl=10, hz=60):
            return [t, [2560, 1440, hz], {"cl.exe": 1} if compiler else {}, 20, 31, {"vmmemWSL": wsl}]
        def replay(samples):
            return series.workload_result(samples, 10, 14, "2560x1440")
        clean = [sample(9, compiler=True), sample(11), sample(12), sample(13), sample(15, wsl=600)]
        self.assertEqual(replay(clean), dict(refresh=60, samples=3, compiler_samples=0, wsl_peak_percent=10))
        self.assertEqual(replay([a[:5] for a in clean])["wsl_peak_percent"], None)
        burst = replay([sample(11), sample(12, compiler=True, wsl=580), sample(13)])
        self.assertEqual((burst["compiler_samples"], burst["wsl_peak_percent"]), (1, 580))
        for bad in ([], [sample(11)], [sample(11), sample(13.5)], [sample(11), sample(13, hz=120)]):
            with self.assertRaises(ValueError):
                replay(bad)

    def test_render_mode_is_verified_against_the_saved_game_log(self):
        name = "skse/SSEDisplayTweaks.log"
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "held").mkdir()
            log = d / "held" / hashlib.sha256(name.encode()).hexdigest()
            for width in ("2560x1440", "3840x2160"):
                data = (f"[Render] Resolution override: ({width})\n"
                        f"[Render] [D3D] Requesting mode: {width}@0 | VSync: 0\n").encode()
                for raw, stamp, valid in ((data, 15, True), (data, 9, False), (data, 21, False),
                                          (data * 2, 15, False), (b"", 15, False),
                                          (data.replace(b"@0", b"0@0"), 15, False)):
                    log.write_bytes(raw)
                    entry = [len(raw), stamp * 10**9, hashlib.sha256(raw).hexdigest(), 1]
                    evidence = {"diagnostic-changes": {name: entry}, "game": {"time": 10},
                                "timing": {"ready_at": 20}}
                    with patch.object(series, "read", side_effect=lambda p: evidence[p.stem]):
                        if valid:
                            self.assertEqual(series.display_mode(d), width)
                            log.write_bytes(raw.replace(b"VSync: 0", b"VSync: 1"))
                        with self.assertRaises(ValueError):
                            series.display_mode(d)

    def test_qhd_trials_require_a_complete_audit_or_application(self):
        for audit in (False, True):
            log = ""
            for name, route in compat.ROUTES.items():
                outcome = ("verified reason=audit checked=21 used=0" if audit and name in ("PhotoMode", "Wheeler")
                           else "active reason=applied checked=1 used=20")
                if name == "Wheeler":
                    outcome = ("verified reason=audit checked=1890 used=0" if audit
                               else "active reason=applied checked=61 used=1829")
                log += (f"[I] SUITE_COMPAT feature={name} route={route} image=69886a30-003d7000 "
                        f"state={outcome} different=0\n")
            checked, used = (21, 0) if audit else (1, 20)
            log += (f"[I] PHOTO_RESIZE installed=1 native=0 checked={checked} used={used} different=0 disable=0\n"
                    f"[I] IMAGE_COUNTS part=icons native=0 eligible=1890 used={0 if audit else 1829} "
                    f"checked={1890 if audit else 61} different=0 pixels=495516176 sequence=0675fff2623dba83\n"
                    f"[I] IMAGE_COUNTS part=photos native=0 eligible=21 used={used} checked={checked} "
                    "different=0 pixels=174182400 sequence=07c88deee0f667e0\n"
                    "[I] IMAGE_RESULT ready=1 other=0 disable=0\n")
            self.assertEqual(installed.image_result(log, audit)["sequence"], "07c88deee0f667e0")
            native_4k = log.replace(f"PHOTO_RESIZE installed=1 native=0 checked={checked} used={used}",
                                    "PHOTO_RESIZE installed=0 native=0 checked=0 used=0")
            self.assertEqual(installed.image_result(native_4k, audit, display="3840x2160"),
                             installed.image_result(log, audit))
            for invalid, display in ((native_4k, "2560x1440"), (log, "3840x2160"), (log, "1920x1080"),
                                     (native_4k.replace("eligible=21", "eligible=20"), "3840x2160"),
                                     (native_4k.replace("installed=0", "installed=1"), "3840x2160"),
                                     (native_4k.replace("checked=0 used=0", "checked=1 used=0"), "3840x2160")):
                with self.assertRaises(ValueError):
                    installed.image_result(invalid, audit, display=display)
            for bad in (log + log, log.replace("different=0 disable", "different=1 disable"),
                        log.replace("native=0", "native=1"), log.replace("eligible=21", "eligible=20"),
                        log.replace("other=0", "other=1"), log.replace("PHOTO_RESIZE", "NO_RESIZE"),
                        log.replace("eligible=1890", "eligible=1889"), log.replace("0675fff", "1675fff"),
                        log.replace("checked=61 ", "checked=60 ", 1) if not audit else
                        log.replace("checked=1890 ", "checked=1889 ", 1)):
                with self.assertRaises(ValueError):
                    installed.image_result(bad, audit)
            with self.assertRaises(ValueError):
                installed.image_result(log, not audit)

    def test_qhd_uses_full_ini_and_only_audits_images(self):
        for dll in installed.PRIVATE_BUILDS:
            pair = installed.FULL_PAIRS[installed.FULL1232] | {installed.PAIR[0]: dll}
            self.assertTrue(installed.supported_install(installed.FULL1232, pair))
            self.assertFalse(installed.supported_install(installed.FULL1231, pair))
            self.assertFalse(installed.supported_install(installed.FULL1232, pair | {installed.PAIR[1]: "other"}))
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            source = base / installed.FULL1232 / "SKSE/Plugins"
            source.mkdir(parents=True)
            candidate = base / "trial"
            candidate.mkdir()
            ini = b"[Images]\r\nEnabled=1\r\nAudit=0\r\n[MenuFaces]\r\nEnabled=1\r\nAudit=0\r\n"
            for folder in (source, candidate):
                (folder / installed.PAIR[0]).write_bytes(folder.name.encode())
                (folder / installed.PAIR[1]).write_bytes(ini)
            pins = {name: guard.sha(source / name) for name in installed.PAIR}
            with patch.object(installed, "BUILD", base), patch.dict(installed.FULL_PAIRS, {installed.FULL1232: pins}):
                for mode in installed.IMAGE_TRIALS:
                    installed.prepare_overlay(base / mode, source, candidate, mode)
                    expected = ini if mode == "image-trial" else ini.replace(b"Audit=0", b"Audit=1", 1)
                    self.assertEqual((base / mode / installed.PAIR[1]).read_bytes(), expected)
                (source / installed.PAIR[0]).write_bytes(b"private")
                with self.assertRaises(ValueError):
                    installed.prepare_overlay(base / "unknown", source, candidate, "image-trial")
                with patch.object(installed, "PRIVATE_BUILDS", (guard.sha(source / installed.PAIR[0]),)):
                    installed.prepare_overlay(base / "private", source, candidate, "image-trial")
                    self.assertEqual((base / "private" / installed.PAIR[1]).read_bytes(), ini)
                (source / installed.PAIR[0]).write_bytes(source.name.encode())
                (candidate / installed.PAIR[1]).write_bytes(ini + b"\n")
                with self.assertRaises(ValueError):
                    installed.prepare_overlay(base / "bad", source, candidate, "image-trial")

    def test_ied_intro_is_the_only_permitted_coordinate(self):
        old = b"[Window][###ied_intro]\r\nPos=1750,110\r\nSize=500,200\r\n[Window][Other]\r\nPos=9,7\r\n"
        moved = old.replace(b"1750", b"1110")
        self.assertTrue(mo2_ui.intro_moved(old, moved))
        for other in (old, moved.replace(b"500", b"450"), moved.replace(b"9,7", b"9,6"),
                      moved.replace(b"1110", b"11.1"), moved + moved, b""):
            self.assertFalse(mo2_ui.intro_moved(old, other))

    def test_target_and_delay_must_be_unambiguous(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            binary = root / "skse64_loader.exe"
            binary.write_bytes(b"loader")
            data = ("[customExecutables]\n1\\title=SKSE\n1\\arguments=\n1\\binary=" + str(binary) +
                    "\n1\\workingDirectory=" + str(root / "Stock Game") + "\n").encode()
            self.assertEqual(mo2_ui.check_target(data, root), guard.sha(binary))
            for extra in (b"1\\title=SKSE\n", b"2\\title=skse\n", b"1\\hide=true\n"):
                with self.assertRaises(ValueError):
                    mo2_ui.check_target(data + extra, root)
            with self.assertRaises(ValueError):
                mo2_ui.check_target(data.replace(b"arguments=", b"arguments=wrong"), root)
        for n in (-1, 121, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                mo2_ui.validate_delay(n)

    def test_replay_requires_the_real_press_and_clock(self):
        press = dict(method="uia", control="startButton", target="SKSE", pid=44, delay=1,
                     profile="Boost QA T322", shown=20, enabled=22, pressed=23, returned=23.1,
                     controls=["executablesListBox", "profileBox", "startButton"])
        records = {"launch.json": dict(pid=44, mo=10), mo2_ui.MARK: dict(delay=1), mo2_ui.PRESS: press}
        with patch.object(mo2_ui, "read", side_effect=lambda p: records[p.name]):
            self.assertEqual(mo2_ui.timing(Path("T322"), 26), dict(mo_to_press_sec=13, press_to_game_sec=3))
            for change in (dict(pid=1), dict(profile="Other"), dict(target="Other"), dict(method="shortcut"),
                           dict(pressed=22.5), dict(pressed=26), dict(controls=[]), dict(error="COMError"),
                           dict(shown=9), dict(returned=27), dict(delay=0)):
                records[mo2_ui.PRESS] = press | change
                with self.assertRaises(ValueError):
                    mo2_ui.timing(Path("T322"), 26)

    def test_invoke_rechecks_live_selection_and_does_not_retry(self):
        api = Mock()
        found = {k: Mock(CurrentProcessId=7, CurrentIsEnabled=True, CurrentIsOffscreen=False)
                 for k in ("profileBox", "executablesListBox", "startButton")}
        action = found["startButton"].GetCurrentPattern.return_value.QueryInterface.return_value.Invoke
        def invoke(profile="Trial", target="SKSE", alive=True):
            found["profileBox"].GetCurrentPropertyValue.return_value = profile
            found["executablesListBox"].GetCurrentPropertyValue.return_value = target
            mo2_ui.invoke(found, api, "Trial", 7, lambda: alive, 0, evidence)
        evidence = {}
        for bad in (dict(profile="Other"), dict(target="Other"), dict(alive=False)):
            with self.assertRaises(ValueError):
                invoke(**bad)
        action.assert_not_called()
        self.assertNotIn("pressed", evidence)
        action.side_effect = OSError("UIA disconnected")
        with self.assertRaises(OSError):
            invoke()
        action.assert_called_once_with()
        self.assertIn("pressed", evidence)
        self.assertNotIn("returned", evidence)

    def test_window_state_is_ignored_and_nothing_else(self):
        self.assertFalse(guard.normal_ini(BEFORE, CLOSED, "Original", "Trial"))
        self.assertTrue(accepted(CLOSED))
        self.assertEqual(mo2_ui.changed_ui_keys(BEFORE, CLOSED), [
            "Geometry/MainWindow_geometry", "PluginPersistance/Bethesda%20Plugin%20Manager\\plugin_list_scroll",
            "Settings/filter_regex", "Widgets/MainWindow_tabWidget_index"])
        for other in (CLOSED.replace(b"log_level=2", b"log_level=3"),
                      CLOSED.replace(b"FOMOD%20Scanner\\enabled=true", b"FOMOD%20Scanner\\enabled=false"),
                      CLOSED.replace(b"gameName=Skyrim Special Edition", b"gameName=Other"),
                      CLOSED.replace(b"=10", b"=11")):
            self.assertFalse(accepted(other))

    def test_new_or_moved_state_is_not_hidden(self):
        added = CLOSED.replace(b"filter_regex=true\r\n", b"filter_regex=true\r\nregex_extended=true\r\n")
        self.assertFalse(accepted(added))
        moved = CLOSED.replace(b"[Widgets]\r\nMainWindow_tabWidget_index=2\r\n\r\n", b"") + \
            b"\r\n[Widgets]\r\nMainWindow_tabWidget_index=2\r\n"
        self.assertFalse(accepted(moved))
        self.assertTrue(accepted(BEFORE))

    def test_log_marks_after_launch_only(self):
        log = ("[2026-12-21 01:00:00.000 I] [common_log.py:25] [RootBuilder] Build complete!\n"
               "[2026-12-21 01:00:05.500 I] [common_log.py:25] [RootBuilder] Clear complete!\n")
        at = 1797814800.0  # 2026-12-21 01:00:00 UTC
        self.assertTrue(mo2_ui.cleared_since(log, at + 5))
        self.assertFalse(mo2_ui.cleared_since(log, at + 6))
        self.assertTrue(mo2_ui.built_since(log, at))
        self.assertFalse(mo2_ui.built_since(log, at + 1))

    def test_window_trial_never_counts_in_the_series(self):
        files = {"starting": dict(diagnostic=False), "timing": dict(mo_to_ready_sec=50), "complete": {}, "ui": {}}
        with patch.object(series, "read", side_effect=lambda p: files[p.stem]), \
                patch.object(Path, "exists", autospec=True, side_effect=lambda p: p.stem in files), \
                patch.object(Path, "is_file", autospec=True, side_effect=lambda p: p.stem in files):
            row = series.attempt(Path("T322"))
        self.assertEqual((row["mode"], row["valid"], row["under60"]), ("ui-trial", False, False))


if __name__ == "__main__":
    unittest.main()
