"""Negative tests for the already-installed Full trial path. No live MO2 required."""
import contextlib
from contextlib import ExitStack
from datetime import datetime
import os
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from startup.suite.harness import installed as live
from startup.suite.harness.installed_guard import (
    copy_file, observed_file, record, restore_file, sha, stamp,
)


class InstalledTrialTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.d = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.t = object.__new__(live.Trial)
        self.t.d = self.d

    def test_snapshot_ends_with_its_trial_step(self):
        script = self.d / "support/snapshot.py"
        script.parent.mkdir()
        script.write_text("import pathlib, sys, time\nd = pathlib.Path(sys.argv[2])\n(d / 'began').touch()\n"
                          "time.sleep(float((d / 'seconds').read_text()))\n(d / 'ended').touch()\nsys.exit(sys.argv[1] == 'bad')\n")
        self.t.root, self.t.original = self.d, "Live"
        with patch.object(live, "HERE", self.d):
            (self.d / "seconds").write_text("0.3")
            with self.t.snapshotting("good"):
                self.assertFalse((self.d / "ended").exists())
            self.assertTrue((self.d / "ended").exists())
            with self.assertRaisesRegex(ValueError, "Snapshot failed: bad"):
                self.t.snapshot("bad")
            for name in ("began", "ended"):
                (self.d / name).unlink()
            # A step that fails gives the lock back, so its snapshot may not go on reading and copying.
            (self.d / "seconds").write_text("1")
            with self.assertRaisesRegex(RuntimeError, "copy failed"), self.t.snapshotting("good"):
                while not (self.d / "began").exists():
                    live.time.sleep(0.01)
                raise RuntimeError("copy failed")
            live.time.sleep(1.3)
            self.assertFalse((self.d / "ended").exists())

    def test_every_change_reaches_the_lock(self):
        lock = self.d / "lock.ps1"
        lock.write_text("""param([Parameter(Position = 0)][string]$Action, [string]$Id, [string]$Path, [string]$Backup, [string]$Note)
if ($Path -like '*refused*') { '{"error":"refused"}'; exit 6 }
[IO.File]::AppendAllText("$PSScriptRoot\\calls.txt", "$Action|$Id|$Path|$Backup|$Note`n")
'{"added":true}'
exit 0
""", encoding="utf-8")
        self.t.tag, self.t.lock, self.t.key = "T123", lock, self.d / "key"
        self.t.key.write_bytes(b"own")
        changes = [(self.d / "모드 [한글] $x", self.d / "백업 'a'"), (self.d / "b", self.d / "c")]
        with patch.object(live, "protect", side_effect=lambda data, *_: data):
            self.t.register(*changes)
            rows = [line.split("|") for line in (self.d / "calls.txt").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([row[:4] for row in rows], [["add-change", "own", str(p), str(b)] for p, b in changes])
            self.assertTrue(all(row[4].endswith("startup.suite.harness.installed T123 recover") for row in rows))
            with self.assertRaisesRegex(RuntimeError, "add-changes failed"):
                self.t.register((self.d / "d", self.d / "c"), (self.d / "refused", self.d / "c"), (self.d / "e", self.d / "c"))
        self.assertEqual([line.split("|")[2] for line in (self.d / "calls.txt").read_text(encoding="utf-8").splitlines()[2:]],
                         [str(self.d / "d")])
        with patch.object(live, "protect", side_effect=lambda data, *_: data), \
                patch.object(live, "ps", return_value={"added": 1}), self.assertRaisesRegex(ValueError, "not registered"):
            self.t.register(*changes)

    def test_freeze_or_watchdog_alone_blocks_success(self):
        log = self.d / "CrashLogger.log"
        text = ("[23:59:59.900] [1] [I] Freeze detection enabled (idle 45 s, busy 300 s)\n"
                "[00:00:01.124] [2] [I] Freeze watchdog: first heartbeat on thread 2\n")
        self.t.logs = {"tullius": self.d / "tullius", "fg": self.d / "fg"}
        record(self.d / "launch.json", {"mo": 1})
        for filename, contents, count in [(None, text, 0), ("freezedump-test.log", text, 1),
                                           (None, text + "Main thread unresponsive for 59 s", 1),
                                           ("nr_fg.dmp", text, 1)]:
            with self.subTest(filename=filename, count=count), patch.object(live, "LOGS", self.d):
                log.write_text(contents)
                if filename:
                    (self.d / filename).touch()
                self.t.capture_crashes()
                self.assertEqual(len(live.read(self.d / "crashes.json")), count)
                self.assertEqual(live.read(self.d / "watchdog.json")["elapsed_ms"], 1224)
                for name in ("crashes.json", "watchdog.json", filename):
                    if name:
                        (self.d / name).unlink()

    def test_private_appdata_copy_stops_before_any_lock(self):
        real = os.path.realpath
        with tempfile.TemporaryDirectory() as folder:
            local = Path(folder)
            state = local / "devbench/se/runtime.json"
            cache = local / "SkyrimStartup/FontCache/fonts-v1.bin"
            for path in (state, cache):
                path.parent.mkdir(parents=True)
                path.write_bytes(b"{}")
            self.assertEqual(live.redirected(local), [])
            for hidden in (state, cache):
                def packaged(path, **options):
                    if Path(path) == hidden:
                        return str(local / "Packages/App/LocalCache/Local" / hidden.relative_to(local))
                    return real(path, **options)
                with self.subTest(hidden=hidden.name), patch("os.path.realpath", packaged):
                    self.assertEqual(live.redirected(local), [hidden])
                    with patch.dict(os.environ, LOCALAPPDATA=str(local)), \
                            patch.object(live, "ps", side_effect=AssertionError("lock tool reached")), \
                            self.assertRaisesRegex(ValueError, "private copy"):
                        live.Trial("T001")
            # A redirected root hides every file in the same way. A shared folder link does not.
            for target, expected in (("Packages/App/LocalCache/Local", 2), ("D:/Shared/Local", 0)):
                with self.subTest(target=target), patch("os.path.realpath", lambda p, **_: str(
                        Path("C:/Users/me/AppData/Local") / target / Path(p).relative_to(local))):
                    self.assertEqual(len([p for p in live.redirected(local) if p.is_file()]), expected)

    def test_exact_slot_rejects_filter_echo_substring_and_duplicates(self):
        good = dict(count=1, returned=1, truncated=False, saves=[dict(name=live.SLOT)])
        self.assertTrue(live.exact_slot(good))
        for patch_data in [dict(count=2), dict(returned=0), dict(truncated=True),
                           dict(saves=[], filter=live.SLOT), dict(saves=[dict(name=live.SLOT + "_x")])]:
            self.assertFalse(live.exact_slot({**good, **patch_data}))

    def test_smart_talk_only_global_hash_can_change(self):
        before = b'{"GlobalHash":123,"PluginsHash":90,"QuestTopics":{"a":[42]}}'
        updated = before.replace(b"123", b"18446744073709551615")
        self.assertTrue(live.smart_talk_delta(before, updated))
        for value in (b"0", b"-1", b"012", b"18446744073709551616", b"1.5"):
            self.assertEqual(live.smart_talk_delta(before, before.replace(b"123", value)), value == b"0")
        for bad in (updated.replace(b"90", b"91"), updated.replace(b"42", b"43"),
                    updated.replace(b"QuestTopics", b"Other"), updated + b"\n", b"{}"):
            self.assertFalse(live.smart_talk_delta(before, bad))
        self.assertFalse(live.smart_talk_delta(before[:-1], updated[:-1]))

    def test_smart_talk_rebuild_needs_its_own_complete_write(self):
        after = b'{"GlobalHash":2,"PluginsHash":9,"QuestTopics":{"Skyrim.esm":[1]}}'
        start = b"[2026-12-20 16:34:57] [info] No valid cache. Generating quest topics from scratch...\n"
        done = b"[2026-12-20 16:35:05] [info] Quest topic cache initialization DONE after 8.385131 seconds\n"
        at = datetime(2026, 12, 20, 16, 35, 5, 111000).timestamp()
        self.assertTrue(live.smart_talk_rebuilt(after, start + done, at))
        for data, trace, written in (
                (after, start, at), (after, done, at), (after, start + done * 2, at), (after[:-1], start + done, at),
                (after.replace(b'{"Skyrim.esm":[1]}', b"{}"), start + done, at), (b"[]", start + done, at),
                (after.replace(b":9,", b":null,"), start + done, at), (after.replace(b":2,", b':"2",'), start + done, at),
                (after, start + done, at + 3), (after, start + done, at - 20)):
            with self.subTest(data=data, trace=trace, written=written):
                self.assertFalse(live.smart_talk_rebuilt(data, trace, written))

    def test_failed_measurement_stops_observer(self):
        from threading import Event
        from startup.dispatch.observe import capture
        (self.d / "skse64.log").write_bytes(b"partial")
        cancel = Event()
        cancel.set()
        out = self.d / "arrival.json"
        with patch("startup.dispatch.observe.sleep", side_effect=AssertionError("kept waiting")), \
                self.assertRaisesRegex(ValueError, "Incomplete observation"):
            capture(self.d, dict(game_pid=1, game="2020-01-01T00:00:00"), out,
                    timeout_sec=480, cancel=cancel)
        self.assertFalse(live.read(out)["closed"])

    def test_background_gate_for_formal_and_paired_diagnostics(self):
        for diagnostic, plan in [(False, {}), (True, {"name_scan": "on"}),
                                 (True, {"name_scan": "off"}), (True, {"name_scan": "audit"}),
                                 (True, {"mode": "rdf-full-audit"}), (True, {"mode": "rdf-full"})]:
            with self.subTest(plan=plan):
                with patch.object(live, "background", side_effect=[2.3, 2.1, 2.0]) as cpu:
                    self.assertEqual(live.launch_background(diagnostic, plan), 2)
                    self.assertEqual(cpu.call_count, 3)
                with patch.object(live, "background", return_value=2.25) as cpu:
                    with self.assertRaisesRegex(ValueError, "Background CPU high"):
                        live.launch_background(diagnostic, plan)
                    self.assertEqual(cpu.call_count, 180 if diagnostic else 20)
        with patch.object(live.time, "monotonic", side_effect=[1, 602]), \
                patch.object(live, "background", return_value=2.25) as cpu:
            with self.assertRaisesRegex(ValueError, "Background CPU high"):
                live.launch_background(True, {"name_scan": "on"})
            cpu.assert_called_once()
        with patch.object(live, "background", return_value=2.25) as cpu:
            self.assertEqual(live.launch_background(True, {"mode": "no-adapters"}), 2.25)
            cpu.assert_called_once()

    def test_menu_needs_sps_and_closed_loading_screen(self):
        good = dict(status="connected", atMainMenu=True, controlsReady=True, inputReady=True,
                    inputTool="sps_input", messageBoxOpen=False, openMenus=["Main Menu"])
        self.assertTrue(live.ready_menu(good))
        for change in [dict(inputTool="input"), dict(openMenus=["Main Menu", "Loading Menu"]),
                       dict(controlsReady=False), dict(messageBoxOpen=True), dict(inputReady=False)]:
            self.assertFalse(live.ready_menu({**good, **change}))
        self.assertEqual(live.elapsed("23:59:59.990", "00:00:00.010"), 20)

    def test_ambiguous_interrupted_launch_cannot_release_or_modify(self):
        record(self.d / "starting.json", {})
        record(self.d / "plan.json", {})
        with patch.object(self.t, "own"), patch.object(live, "ps") as invoke:
            with self.assertRaisesRegex(ValueError, "Interrupted launch"):
                self.t.recover()
            invoke.assert_not_called()

    def test_stock_profile_keeps_order_and_rejects_ambiguous_winner(self):
        base = b"+" + live.RDF.encode() + b"\n"
        fix = b"+" + live.RDF_FIX.encode() + b"\r\n"
        self.assertEqual(live.stock_rdf_order(b"#\r\n" + fix + base), b"#\r\n-" + fix[1:] + base)
        for bad in (base, fix, base + fix, fix * 2 + base, fix + base + b"-" + fix[1:]):
            with self.assertRaisesRegex(ValueError, "RDF layout"):
                live.stock_rdf_order(bad)

    def test_full_rdf_accepts_only_disabled_or_absent_private_fix(self):
        base = ("+" + live.RDF + "\r\n").encode()
        fix = ("-" + live.RDF_FIX + "\r\n").encode()
        enabled = b"+" + fix[1:]
        for mode in ("rdf-full-audit", "rdf-full"):
            self.assertEqual(live.stock_rdf_order(fix + base, mode), fix + base)
            self.assertEqual(live.stock_rdf_order(base, mode), base)
            for bad in (fix, enabled + base, enabled.upper() + base, fix * 2 + base, enabled + fix + base, fix + base * 2):
                with self.assertRaisesRegex(ValueError, "RDF layout"):
                    live.stock_rdf_order(bad, mode)

    def test_full_stock_provider_without_private_assets(self):
        profile = self.d / "profile"
        profile.mkdir()
        stock = self.d / "mods" / live.RDF / "SKSE/Plugins/RaceSwapper.dll"
        stock.parent.mkdir(parents=True)
        stock.write_bytes(b"original")
        order = profile / "modlist.txt"
        base = "+" + live.RDF + "\n"
        for off in ("", "-" + live.RDF_FIX + "\n"):
            order.write_text(off + base)
            self.assertEqual(live.verify_rdf(self.d, profile, "rdf-full"), sha(stock))
        other = self.d / "overwrite/SKSE/Plugins/RaceSwapper.dll"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "RDF winner"):
            live.verify_rdf(self.d, profile, "rdf-full")

    def test_rdf_results_require_matching_counts_and_single_activation(self):
        line = ("RDF_PROBE installed=1 audit=false\nRDF_RESULT calls=102 hits=99 released=99 missing=1 "
                "empty=2 other=0 different=0 invalid=0 paths=ab11223344556677 decisions=0123456789abcdef")
        result = live.check_probe(line, "rdf-probe")
        audit = line.replace("false", "true").replace("=99", "=0")
        self.assertEqual(live.check_probe(audit, "rdf-audit"), result)
        self.assertEqual(live.check_probe(audit, "rdf-full-audit"), result)
        self.assertEqual(live.check_probe(line, "rdf-full"), result)
        for wrong, mode in ((audit, "rdf-full"), (line, "rdf-full-audit")):
            with self.assertRaises(ValueError):
                live.check_probe(wrong, mode)
        self.assertTrue(live.check_probe("RDF_PROBE skipped=no_unique_expression", "rdf-installed")["skipped"])
        for bad in (line*2, audit, "", line.replace("released=99", "released=98"),
                    *(line.replace(key+"=0", key+"=1") for key in ("other","invalid","different"))):
            with self.assertRaises(ValueError):
                live.check_probe(bad, "rdf-probe")
        with self.assertRaises(ValueError):
            live.check_probe(line, "rdf-installed")

    def test_stock_load_requires_same_menu_build_and_matching_results(self):
        p = self.d / "T003"
        (p / "logs").mkdir(parents=True)
        plan = {"mode": "rdf-probe", "suite": {live.PAIR[0]: "dll"}, "pair": {"save": "original"}}
        for folder in (p, self.d):
            record(folder / "plan.json", plan)
            record(folder / "stock.json", {"hash": "stock"})
            record(folder / "layout.json", {"plugins": "same"})
        for name in ("diagnostic", "released", "saves-restored", "crashes"):
            record(p / (name + ".json"), {})
        record(p / "checked.json", {"menu_only": True})
        log = ("RDF_PROBE installed=1 audit=false\nRDF_RESULT calls=3 hits=2 released=2 missing=1 "
               "empty=0 other=0 different=0 invalid=0 paths=1111222233334444 decisions=0123456789abcdef")
        result = live.check_probe(log, "rdf-probe")
        record(p / "rdf-result.json", result)
        record(p / "rdf-reference.json", {"expected": result})
        target = p / "logs/ActiveStartupSuite.log"
        target.write_text(log, encoding="utf-8")
        with patch.object(live, "RUNS", self.d):
            self.assertEqual(live.verify_stock_load(self.d, "T003"), result)
            for tag in (None, "../T003"):
                with self.assertRaises(ValueError):
                    live.verify_stock_load(self.d, tag)
            target.write_text(log.replace("decisions=0", "decisions=f"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Prior RDF audit"):
                live.verify_stock_load(self.d, "T003")
            (self.d / "layout.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "evidence mismatch"):
                live.verify_stock_load(self.d, "T003")

    def test_combined_stock_needs_both_modules_and_zero_exit(self):
        prior = self.d / "T020"
        (prior / "logs").mkdir(parents=True)
        plan = {"mode": "rdf-archive", "suite": {live.PAIR[0]: "dll", live.PAIR[1]: "ini"}, "pair": "same"}
        for base in (self.d, prior):
            record(base / "plan.json", plan)
            record(base / "stock.json", {"hash": "stock"})
            record(base / "layout.json", {"layout": "unchanged"})
        for name in ("diagnostic", "released", "saves-restored", "crashes"):
            record(prior / (name + ".json"), {})
        record(prior / "checked.json", {"menu_only": True})
        record(prior / "exit.json", {"pid": 123, "code": 0})
        record(prior / "session.json", {"gameProcessId": 123})
        log = ("BSA_PREFETCH submitted=1\nBSA_RESULT visible=2009 matched=2008 parsed=1987 skipped=21 "
               "tables=10478 hints=176913 ms=3100 cancelled=false error=false\nRDF_PROBE installed=1 audit=false\n"
               "RDF_RESULT calls=3 hits=2 released=2 missing=1 empty=0 other=0 different=0 invalid=0 "
               "paths=1111222233334444 decisions=0123456789abcdef")
        record(prior / "archive-result.json", live.check_archives(log, True))
        result = live.check_probe(log, "rdf-archive")
        record(prior / "rdf-result.json", result)
        record(prior / "rdf-reference.json", {"expected": result})
        target = prior / "logs/ActiveStartupSuite.log"
        target.write_text(log, encoding="utf-8")
        with patch.object(live, "RUNS", self.d):
            self.assertEqual(live.verify_stock_load(self.d, "T020"), result)
            target.write_text(log.replace("3100", "3210"))
            with self.assertRaisesRegex(ValueError, "archive evidence"):
                live.verify_stock_load(self.d, "T020")
            target.write_text(log)
            (prior / "exit.json").write_text('{"pid": 123, "code": 1}')
            with self.assertRaisesRegex(ValueError, "archive evidence"):
                live.verify_stock_load(self.d, "T020")
            (self.d / "plan.json").write_text('{"mode": "rdf-probe"}')
            with self.assertRaisesRegex(ValueError, "menu evidence"):
                live.verify_stock_load(self.d, "T020")

    def test_full_stock_requires_same_activated_build_assets_and_both_restored_stages(self):
        import gzip
        import json
        layout = {"plugins": {"raceswapper.dll": "stock", "pglite.dll": "pg"}}
        plan = {"mode": "rdf-full", "suite": dict(zip(live.PAIR, ["dll", "ini"])),
                "fingerprint": live.fingerprint(layout), "pair": "same"}
        line = ("BSA_PREFETCH submitted=1\nBSA_RESULT visible=3 matched=2 parsed=2 skipped=0 "
                "tables=9 hints=15 ms=300 cancelled=false error=false\nRDF_PROBE installed=1 audit=false\n"
                "RDF_RESULT calls=3 hits=2 released=2 missing=1 empty=0 other=0 different=0 invalid=0 "
                "paths=1111222233334444 decisions=0123456789abcdef")
        result = live.check_probe(line, "rdf-full")
        ref = dict(reference="T001", expected=result)
        audit, menu = (self.d / tag for tag in ("T001", "T002"))
        for folder in (self.d, audit, menu):
            folder.mkdir(exist_ok=True)
            variant = plan
            if folder == audit:
                variant = dict(plan, mode="rdf-full-audit", suite=dict(zip(live.PAIR, ["dll", "audit"])))
            for name, data in (("layout", layout), ("plan", variant), ("stock", {"hash": "stock"})):
                record(folder / (name + ".json"), data)
            with gzip.open(folder / "before.gz", "wt") as stream:
                json.dump({"mods/A/Meshes/test.hkx": [1, 234]}, stream)
            if folder != audit:
                record(folder / "rdf-reference.json", ref)
            if folder == self.d:
                continue
            log = line if folder == menu else line.replace("audit=false", "audit=true").replace("=2 released=2", "=0 released=0")
            (folder / "logs").mkdir()
            (folder / "logs/ActiveStartupSuite.log").write_text(log)
            for name, data in (("diagnostic", {}), ("released", {}), ("crashes", []), ("checked", dict(menu_only=True)),
                               ("session", dict(gameProcessId=3)), ("exit", dict(pid=3, code=0)),
                               ("race-winner", dict(pid=3, sha256="stock")), ("winner", variant["suite"]),
                               ("restored", dict(changed={}, added={})), ("saves-before", dict(files=["a"])),
                               ("saves-restored", dict(files=["a"])), ("archive-result", live.check_archives(log, True)),
                               ("rdf-result", result)):
                record(folder / (name + ".json"), data)
        with patch.object(live, "RUNS", self.d):
            self.assertEqual(live.verify_full_menu(self.d, audit, "rdf-full-audit"), result)
            self.assertEqual(live.verify_stock_load(self.d, "T002"), result)
            with self.assertRaises(ValueError):
                live.verify_stock_load(self.d, "T001")
            for key, data in (("race-winner", dict(pid=3, sha256="private")), ("exit", dict(pid=3, code=1)),
                              ("restored", dict(changed={"external": 1}, added={})),
                              ("saves-restored", dict(files=[])), ("crashes", ["freeze"]),
                              ("rdf-reference", dict(ref, reference="T005"))):
                item = menu / (key + ".json")
                previous = item.read_bytes()
                item.write_text(json.dumps(data))
                with self.assertRaises(ValueError):
                    live.verify_stock_load(self.d, "T002")
                item.write_bytes(previous)
            # An OAR audit runs with the proven RDF accelerator. It can
            # authorize an isolated on/off comparison, never a save load.
            current = dict(plan, name_scan="on", name_reference="T002",
                           suite=dict(zip(live.PAIR, ["dll", live.name_signature("on")])))
            original = dict(plan, name_scan="audit",
                            suite=dict(zip(live.PAIR, ["dll", live.name_signature("audit")])))
            (self.d / "plan.json").write_text(json.dumps(current))
            (menu / "plan.json").write_text(json.dumps(original))
            (menu / "winner.json").write_text(json.dumps(original["suite"]))
            log = line + ("\n[I] OAR_NAMES_SCAN installed=1 audit=true tid=15 form=DI\n"
                          "[I] OAR_NAMES_RESULT loops=30 visits=90 checked=30 skipped=0 possible=60 "
                          "largest=4 fallback=0 different=0 other=0 disable=0\n")
            (menu / "logs/ActiveStartupSuite.log").write_text(log)
            record(menu / "arrival.json", {"tid": 15})
            record(menu / "name-result.json", live.oar_names.evidence("audit", log, 15))
            self.assertEqual(live.verify_full_menu(self.d, menu, "rdf-full", name_audit=True), result)
            self.assertEqual(live.verify_full_menu(self.d, audit, "rdf-full-audit"), result)
            with self.assertRaises(ValueError):
                live.verify_stock_load(self.d, "T002")
            for change in (dict(name_reference="T008"), dict(name_scan="off"), dict(suite=original["suite"])):
                (self.d / "plan.json").write_text(json.dumps(dict(current, **change)))
                with self.assertRaises(ValueError):
                    live.verify_full_menu(self.d, menu, "rdf-full", name_audit=True)
            (self.d / "plan.json").write_text(json.dumps(plan))
            (menu / "plan.json").write_text(json.dumps(plan))
            (menu / "winner.json").write_text(json.dumps(plan["suite"]))
            (menu / "logs/ActiveStartupSuite.log").write_text(line)
            self.assertEqual(live.verify_stock_load(self.d, "T002"), result)
            with gzip.open(menu / "before.gz", "wt") as stream:
                json.dump({"mods/A/Meshes/test.hkx": [1, 235]}, stream)
            with self.assertRaises(ValueError):
                live.verify_stock_load(self.d, "T002")

    def test_archive_hints_are_explicit_and_complete(self):
        line = ("BSA_PREFETCH submitted=1\nBSA_RESULT visible=2009 matched=2008 parsed=1987 skipped=21 "
                "tables=10478 hints=176913 ms=3100 cancelled=false error=false")
        self.assertEqual(live.check_archives(line, True)["hints"], 176913)
        self.assertFalse(live.check_archives("", False)["enabled"])
        with self.assertRaises(ValueError):
            live.check_archives(line, False)
        for text in ("", line*2, line.replace("176913", "0"), line.replace("176913", "210000"),
                     line.replace("1987", "1970"), line.replace("cancelled=false", "cancelled=true"),
                     line.replace("error=false", "error=true"), line.replace("3100", "21000")):
            with self.assertRaises(ValueError):
                live.check_archives(text, True)

    def test_archive_read_counts_are_additional_to_the_hints(self):
        start = "BSA_PREFETCH submitted=1\n"
        reads = "BSA_READ pages=7 bytes=26519 us=12000 priority=5 failed=false\n"
        end = ("BSA_RESULT visible=7 matched=6 parsed=5 skipped=1 "
               "tables=14 hints=7 ms=72 cancelled=false error=false complete=true")
        good = start + reads + end
        self.assertEqual(live.check_archives(good, True, "read")["read_pages"], 7)
        with self.assertRaises(ValueError):
            live.check_archives(good, True)
        for bad in (start + end, start + reads * 2 + end, reads + start + end,
                    good.replace(" complete=true", ""), good.replace("complete=true", "complete=false"),
                    good + "\n" + end.replace("error=false", "error=true"),
                    good.replace("pages=7", "pages=6"), good.replace("failed=false", "failed=true"),
                    good.replace("26519", "8192"), good.replace("26519", "28673"),
                    good.replace("12000", "200000"), good.replace("priority=5", "priority=1")):
            with self.assertRaises(ValueError):
                live.check_archives(bad, True, "read")

        extra = "BSA_EMBEDDED archives=1 entries=5 hints=6 tables=2\n"
        both = start + extra + reads + end
        self.assertEqual(live.check_archives(both, True, "both")["embedded_hints"], 6)
        self.assertEqual(live.check_archives(start + extra + end, True, "embedded")["embedded"], 1)
        for log, mode in [(both, "read"), (both, "embedded"), (good, "both"), (both, "typo"),
                          (both.replace("entries=5", "entries=2"), "both"),
                          (both.replace("hints=6", "hints=8"), "both"),
                          (both.replace("tables=2", "tables=15"), "both"),
                          (both.replace(extra, extra * 2), "both")]:
            with self.assertRaises(ValueError):
                live.check_archives(log, True, mode)

        control = live.check_archives(start + end, True)
        with_reads = live.check_archives(good, True, "read")
        live.verify_archive_coverage(with_reads, control)
        included = live.check_archives(both, True, "both")
        original = control | dict(parsed=4, skipped=2, hints=1, tables=12)
        live.verify_archive_coverage(included, original)
        for field in ("visible", "matched", "parsed", "skipped", "tables", "hints", "complete"):
            with self.assertRaises(ValueError):
                live.verify_archive_coverage(included, original | {field: 0})

    def test_adapter_free_baseline_rejects_ambiguous_ini_and_partial_activation(self):
        original = (live.HERE.parent / "Universal.ini").read_bytes() + live.ARC_INI + live.RDF_INI
        changed = live.without_adapters(original)
        self.assertEqual(changed.count(b"Enabled=0") - original.count(b"Enabled=0"), 9)
        self.assertIn(live.ARC_INI, changed)
        for bad in (changed, original + live.RDF_INI, original.replace(b"KidTrial", b"Unknown")):
            with self.assertRaisesRegex(ValueError, "Adapter section"):
                live.without_adapters(bad)
        metrics = {"kid": {"count": 5786}, "fcl": {"data_loaded": "12:10:11.000"}}
        log = "SUITE_INIT1 disabled=0 pid=123 modules=12 ini_audit=0"
        live.verify_no_adapters(log, metrics)
        for drift in (log.replace("modules=12", "modules=13"), log + "\n[I] QUERY_START installed=true",
                      log + "\n[I] RDF_PROBE skipped=no_unique_expression", log + "\n[I] FCL_DONE"):
            with self.assertRaisesRegex(ValueError, "Adapter baseline"):
                live.verify_no_adapters(drift, metrics)
        metrics["kid"]["count"] -= 1
        with self.assertRaisesRegex(ValueError, "Adapter baseline"):
            live.verify_no_adapters(log, metrics)

    def test_archive_experiment_changes_only_one_flag(self):
        source = self.d / "original"
        candidate = self.d / "candidate"
        source.mkdir()
        candidate.mkdir()
        data = b"[General]\nEnabled=1\n"
        (source / live.PAIR[1]).write_bytes(data)
        (candidate / live.PAIR[1]).write_bytes(data + live.ARC_INI + live.RDF_INI)
        (candidate / live.PAIR[0]).write_bytes(b"binary")
        with patch.object(live, "BUILD", self.d):
            live.prepare_overlay(self.d / "audit", source, candidate, "rdf-full-audit")
            self.assertEqual((self.d / "audit" / live.PAIR[1]).read_bytes(),
                             data + live.ARC_INI + live.RDF_INI.replace(b"Audit=0", b"Audit=1"))
            for mode in (*live.ARC_TRIAL, "rdf-archive", "rdf-full"):
                live.prepare_overlay(self.d / mode, source, candidate, mode)
                value = b"Enabled=0" if mode == "archive-off" else b"Enabled=1"
                self.assertEqual((self.d / mode / live.PAIR[1]).read_bytes(),
                                 data + live.ARC_INI.replace(b"Enabled=1", value) + live.RDF_INI)
            (candidate / live.PAIR[1]).write_bytes(data + live.ARC_INI + live.RDF_INI + b"\n")
            with self.assertRaisesRegex(ValueError, "Candidate INI"):
                live.prepare_overlay(self.d / "bad", source, candidate, "archive-on")

    def test_name_scan_only_changes_the_isolated_stock_trial(self):
        source, candidate = self.d / "src", self.d / "build"
        source.mkdir()
        candidate.mkdir()
        data = (Path(live.__file__).parent.parent / "Universal.ini").read_bytes()
        trial = data + live.ARC_INI + live.RDF_INI
        (source / live.PAIR[1]).write_bytes(data)
        (candidate / live.PAIR[0]).write_bytes(b"binary")
        (candidate / live.PAIR[1]).write_bytes(trial)
        with patch.object(live, "BUILD", self.d):
            for scan in (None, "on"):
                for trial_mode in live.ARCHIVE_SCANS:
                    out = self.d / f"read-{scan}-{trial_mode}"
                    live.prepare_overlay(out, source, candidate, "rdf-full", scan, archive_scan=trial_mode)
                    self.assertEqual(live.sha(out / live.PAIR[1]), live.name_signature(scan, trial_mode))
                    self.assertNotEqual(live.name_signature(scan, trial_mode), live.name_signature(scan))
                    expected = live.ARC_INI + live.archive_options(trial_mode) + live.RDF_INI
                    self.assertIn(expected, (out / live.PAIR[1]).read_bytes())
            with self.assertRaisesRegex(ValueError, "BSA reads"):
                live.prepare_overlay(self.d / "wrong", source, candidate, "rdf-full-audit", archive_scan="read")
            for kind in live.oar_names.MODES:
                mode = "rdf-full"
                live.prepare_overlay(self.d / kind, source, candidate, mode, kind)
                actual = (self.d / kind / live.PAIR[1]).read_bytes()
                prefix = trial
                self.assertEqual(live.sha(self.d / kind / live.PAIR[1]), live.name_signature(kind))
                self.assertEqual(actual, prefix + live.oar_names.options(kind, mode))
                self.assertEqual((candidate / live.PAIR[1]).read_bytes(), trial)
                self.assertEqual((source / live.PAIR[1]).read_bytes(), data)
        for kind, mode in (("audit", "rdf-full-audit"), ("on", "installed"), ("on", "rdf-full-audit"),
                           ("off", "rdf-audit"), ("unknown", "rdf-full")):
            with self.assertRaises(ValueError):
                live.oar_names.options(kind, mode)

    def test_name_scan_delivery_native_visits_and_unhook(self):
        verify = live.oar_names.evidence
        log = ("[I] OAR_NAMES_SCAN installed=1 audit=true tid=725 form=DI\n"
               "[I] OAR_NAMES_RESULT loops=300 visits=2400 checked=300 skipped=0 possible=2100 "
               "largest=88 fallback=0 different=0 other=0 disable=0\n")
        self.assertEqual(verify("audit", log, 725)["possible"], 2100)
        self.assertFalse(verify("off", "", 725)["enabled"])
        fast = log.replace("true", "false").replace("visits=2400 checked=300 skipped=0",
                                                    "visits=400 checked=17 skipped=2000")
        self.assertEqual(verify("on", fast, 725)["skipped"], 2000)
        stamp = "[I] ActiveStartupSuite v1-2-2-6\n"
        block = "[I] OAR_NAMES_BLOCK avx2=1 loops=280 possible=1999\n"
        active = stamp + fast.replace("[I] OAR_NAMES_RESULT", block + "[I] OAR_NAMES_RESULT")
        self.assertEqual(verify("on", active, 725)["block_possible"], 1999)
        self.assertEqual(verify("on", active.replace("avx2=1 ", ""), 725)["block_possible"], 1999)  # Since core 1.2.3.13.
        for wrong in (stamp + fast, active + block, stamp + fast + block, active.replace("avx2=1", "avx2=0"),
                      active.replace("280", "300"), active.replace("1999", "2101"), active.replace("280", "1")):
            with self.assertRaises(ValueError):
                verify("on", wrong, 725)
        with self.assertRaises(ValueError):
            verify("off", block, 725)
        refresh = "[I] OAR_REFRESH installed=1 audit=false tid=725\n"
        end = "[I] OAR_REFRESH_RESULT visits=5000 eligible=4800 checked=4098 different=0 other=0 disable=0\n"
        trial = active.replace("1-2-2-6\n", "1-2-2-7\n" + refresh).replace(block, end + block)
        self.assertEqual(verify("on", trial, 725)["refresh_visits"], 5000)
        extra = "[I] OAR_REFRESH_LONG supported=1 eligible=4608 checked=4098\n"
        both = trial.replace("1-2-2-7", "1-2-2-8").replace(end, extra + end.replace(
            "5000 eligible=4800 checked=4098", "10000 eligible=9408 checked=8196"))
        self.assertEqual(verify("on", both, 725)["refresh_long"], 4608)
        for wrong in (both.replace(extra, ""), both.replace("supported=1", "supported=0"),
                      both.replace("4098", "4099"), both.replace("8196", "8197"), both + extra):
            with self.assertRaises(ValueError):
                verify("on", wrong, 725)
        for wrong in (trial.replace(end, ""), trial.replace(block, ""), trial.replace(refresh, ""),
                      trial.replace("4098", "4099"), trial.replace("4800", "5001"),
                      trial.replace("different=0", "different=1", 1), trial.replace("disable=0", "disable=1", 1)):
            with self.assertRaises(ValueError):
                verify("on", wrong, 725)
        for kind, wrong in [("on", log), ("off", fast), ("audit", log + log),
                            ("on", fast.replace("checked=17", "checked=16")),
                            ("on", fast.replace("400", "399")), ("audit", log.replace("725", "726")),
                            ("audit", log.replace("DI", "AR")), ("audit", log + "OAR_PROJECTS installed=true"),
                            ("audit", log.replace("largest=88", "largest=7"))]:
            with self.assertRaises(ValueError):
                verify(kind, wrong, 725)
        for field in ("fallback", "different", "other", "disable"):
            with self.assertRaises(ValueError):
                verify("audit", log.replace(field + "=0", field + "=1"), 725)

    def test_length_toggles_only_in_isolation(self):
        source, candidate = self.d / "original", self.d / "candidate"
        source.mkdir()
        candidate.mkdir()
        data = (Path(live.__file__).parent.parent / "Universal.ini").read_bytes()
        trial = data + live.ARC_INI + live.RDF_INI
        (source / live.PAIR[1]).write_bytes(data)
        (candidate / live.PAIR[0]).write_bytes(b"binary")
        (candidate / live.PAIR[1]).write_bytes(trial)
        with patch.object(live, "BUILD", self.d):
            for mode in live.oar_length.MODES:
                live.prepare_overlay(self.d / mode, source, candidate, mode)
                actual = (self.d / mode / live.PAIR[1]).read_bytes()
                prior = actual.removesuffix(live.oar_length.options(mode))
                self.assertNotEqual(prior, actual)
                self.assertEqual(prior, live.without_adapters(trial, ("OarProjects", "OarBatch")))
                self.assertEqual(prior.count(b"Enabled=0"), trial.count(b"Enabled=0") + 2)
        self.assertEqual((source / live.PAIR[1]).read_bytes(), data)
        self.assertEqual((candidate / live.PAIR[1]).read_bytes(), trial)

    def test_length_requires_original_results_and_restoration(self):
        rows = [dict(plugin="ActiveStartupSuite.dll", utc_ns=10),
                dict(plugin="OpenAnimationReplacer.dll", utc_ns=20, same_read=False,
                     min_ms=25, observed_ms=26, max_ms=27)]
        suite = ("SUITE_INIT1 disabled=0 pid=1 modules=20\n"
                 "OAR_LENGTH installed=1 audit=true import=api-set avx2=true\n"
                 "SUITE_DATA1 pid=1 menu=1\n"
                 "OAR_LENGTH_RESULT seen=true checked=100 different=0 pending=0 restored=true\n"
                 "SUITE_MENU1 pid=1")
        evidence = live.oar_length.evidence
        self.assertEqual(evidence("length-audit", suite, rows)["checked"], 100)
        fast = suite.replace("checked=100", "checked=0").replace("audit=true", "audit=false")
        self.assertTrue(evidence("length-on", fast, rows)["enabled"])
        off = "SUITE_INIT1 disabled=0 pid=1 modules=19"
        self.assertFalse(evidence("length-off", off, rows)["enabled"])
        for bad in (fast, suite.replace("100", "0"), suite.replace("different=0", "different=1"),
                    suite.replace("seen=true", "seen=false"), suite.replace("restored=true", "restored=false"),
                    suite.replace("pending=0", "pending=1"),
                    suite + "\nOAR_LENGTH rollback_failed=1 recovered=true", suite + "\n[I] OAR_PROJECTS installed=1"):
            with self.assertRaises(ValueError):
                evidence("length-audit", bad, rows)
        for bad in (rows[::-1], rows[:1], rows*2, [rows[0], dict(rows[-1], same_read=True)]):
            with self.assertRaises(ValueError):
                evidence("length-audit", suite, bad)

    def test_length_comparison_retains_diagnostics_and_projects(self):
        tag = "[00:01:02.123] [123  ] "
        log = "\n".join(tag + line for line in (
            "[I] Filtered out 8 duplicate animations in project DefaultMale",
            "[I] Filtered out 2 duplicate animations in project DefaultFemale",
            "[E] warning1", "[W] warning2"))
        metric = dict(hashes=30, total_ms=[10, 20, 30])
        outcome = live.oar_length.outcome
        base = outcome(log, metric)
        self.assertEqual(base["messages"], 2)
        self.assertEqual(base, outcome("\n".join(reversed(log.replace("123  ]", "456  ]").splitlines())), metric))
        self.assertNotEqual(base, outcome(log.replace("warning1", "error"), metric))
        self.assertNotEqual(base, outcome(log.replace("8 duplicate", "9 duplicate"), metric))
        with self.assertRaises(ValueError):
            outcome(log.replace("Female", "Male"), metric)

    def test_no_discovery_changes_one_setting_only(self):
        source = self.d / "input"
        source.mkdir()
        data = b"[OarProjects]\r\nDiscoverRoots=1\r\nEnabled=1\r\n"
        (source / live.PAIR[1]).write_bytes(data)
        (source / live.PAIR[0]).write_bytes(b"trial")
        for mode in ("installed", "no-discovery"):
            dest = self.d / mode
            result = live.prepare_overlay(dest, source, None, mode)
            self.assertEqual(result[live.PAIR[0]], sha(source / live.PAIR[0]))
            self.assertEqual((dest / live.PAIR[1]).read_bytes(),
                             data if mode == "installed" else data.replace(b"Roots=1", b"Roots=0"))
        self.assertEqual((source / live.PAIR[1]).read_bytes(), data)
        (source / live.PAIR[1]).write_bytes(data * 2)
        with self.assertRaisesRegex(ValueError, "Discovery setting drift"):
            live.prepare_overlay(self.d / "bad", source, None, "no-discovery")

    def test_same_size_timestamp_and_different_content_are_not_ours(self):
        path, backup, held = (self.d / n for n in ("game.ini", "original", "held"))
        path.write_bytes(b"old")
        original = stamp(path)
        copy_file(path, backup)
        path.write_bytes(b"our")
        first = observed_file(path)
        path.write_bytes(b"new")
        os.utime(path, ns=(first[1], first[1]))
        with self.assertRaisesRegex(ValueError, "Concurrent write"):
            restore_file(path, original, backup, first, held)
        self.assertEqual(path.read_bytes(), b"new")
        self.assertFalse(held.exists())

    def test_resume_after_atomic_move(self):
        path, backup, held = (self.d / n for n in ("game.ini", "original", "held"))
        path.write_bytes(b"old")
        original = stamp(path)
        copy_file(path, backup)
        path.write_bytes(b"our")
        first = observed_file(path)
        copy_file(path, held)
        path.rename(held.with_suffix(".displaced"))
        restore_file(path, original, backup, first, held)
        self.assertEqual(stamp(path), original)
        self.assertEqual(held.read_bytes(), b"our")

    def test_external_write_between_pin_and_rename_is_preserved(self):
        path, backup, held = (self.d / n for n in ("game.ini", "original", "held"))
        path.write_bytes(b"old")
        original = stamp(path)
        copy_file(path, backup)
        path.write_bytes(b"our")
        first = observed_file(path)
        original_rename = Path.rename

        def replace_on_move(p, target):
            if p == path:
                p.write_bytes(b"another app")
            return original_rename(p, target)

        with patch.object(Path, "rename", replace_on_move):
            with self.assertRaisesRegex(ValueError, "Concurrent write while moving"):
                restore_file(path, original, backup, first, held)
        self.assertEqual(path.read_bytes(), b"another app")
        self.assertEqual(held.read_bytes(), b"our")
        self.assertEqual(backup.read_bytes(), b"old")


    def test_expired_lease_is_renewed_only_for_same_owner(self):
        self.t.profile = "QA"
        self.t.key = self.d / "key"
        self.t.key.write_bytes(b"owned")
        self.t.lock = Path("lock")
        state = dict(locked=True, expired=True, lock=dict(profile="QA", id="foreign"), running=[])
        with patch.object(live, "protect", side_effect=lambda data, *_: data), \
             patch.object(live, "busy", return_value=False), patch.object(live, "ps", return_value=state) as ps:
            with self.assertRaisesRegex(ValueError, "Lost lease"):
                self.t.own()
            ps.assert_called_once_with(self.t.lock, "status")
            state["lock"]["id"] = "owned"
            ps.side_effect = [state, {"renewed": True}]
            self.t.own()
            self.assertEqual(ps.call_args.args[1], "renew")

    def test_simulated_installed_round_with_real_snapshot_and_recovery(self):
        """Real disk paths under TemporaryDirectory. All launch and lock calls are fakes."""
        root, build, logs, local = [self.d / name for name in ("MO2", "build", "Documents/SKSE", "local")]
        profile = root / "profiles/Live"
        suite = root / "mods" / live.BASE / "SKSE/Plugins"
        plugin = root / "mods/Sample/SKSE/Plugins/Sample.ini"
        classification = plugin.parent / "PGLite/cache/classification.bin"
        classification.parent.mkdir(parents=True)
        classification.write_bytes(b"prior classification cache")
        ime = root / "mods/Sample/interface/SimpleIME/SimpleIME.toml"
        ime.parent.mkdir(parents=True)
        ime.write_bytes(b"sample")
        original_ime = stamp(ime)
        cache = local / "SkyrimStartup/FontCache/fonts-v1.bin"
        for path in (profile / "saves", suite, cache.parent, build / "beta2", logs, root / "logs", root / "Stock Game",
                     build / "gate2-recovery", local / "Skyrim Special Edition",
                     root / "overwrite/SKSE/Plugins/Tullius Ctd Logs",
                     root / "overwrite/UpscalerBasePlugin/Apex Neural Rendering FG/dlssg"):
            path.mkdir(parents=True, exist_ok=True)
        record(build / "beta2/audit.json", {"changed": [r"mods\Sample\SKSE\Plugins\Sample.ini"], "removed": []})
        (local / "Skyrim Special Edition/Plugins.sseviewsettings").write_bytes(b"x")
        plugin.write_bytes(b"initial")
        cache.write_bytes(b"cache")
        (suite / live.PAIR[0]).write_bytes(b"fake")
        (suite / live.PAIR[1]).write_bytes(b"DiscoverRoots=1\n")
        ini = root / "ModOrganizer.ini"
        ini.write_bytes(b"selected_profile=@ByteArray(Live)\nEndorseAll\\launchCount=9\n")
        (profile / "settings.ini").write_text("LocalSaves=true\nLocalSettings=true\n")
        (profile / "modlist.txt").write_bytes(("+" + live.BASE + "\n+Sample\n").encode())
        for name in ("skyrim.ini", "skyrimprefs.ini", "skyrimcustom.ini", "loadorder.txt", "plugins.txt"):
            (profile / name).write_bytes(b"test")
        for ext in (".ess", ".skse"):
            (profile / "saves" / ("Sample" + ext)).write_bytes(b"save")
        mo_log = root / "logs/mo_interface.log"
        mo_log.write_bytes(b"prior\n")
        skse = logs / "ActiveStartupSuite.log"
        skse.write_bytes(b"old")
        def original():
            return {str(p): stamp(p) for folder in (root, logs, local)
                    for p in folder.rglob("*") if p.is_file()}
        baseline = original()
        lock = dict(id="own", profile="Boost QA T001", expiresUnix=9999999999)
        released, refused = [], []

        def fake_ps(_, action, *args, data=()):
            if action == "release" and not refused:
                released.append(args)
            return {
                "Paths": dict(mo2_root=str(root), lock=str(self.d / "lock"), test_profile="Live"),
                "acquire": dict(acquired=True, lock=lock),
                "status": dict(locked=True, expired=False, lock=lock, running=[]),
                "add-changes": dict(added=len(data)), "renew": dict(renewed=True), "release": dict(released=not refused)
            }[action]

        with patch.dict(os.environ, LOCALAPPDATA=str(local)), \
             patch.multiple(live, BUILD=build, RUNS=build / "runs", LOGS=logs, INDOOR="Sample",
                            INSTALLED={n: sha(suite / n) for n in live.PAIR}, ps=fake_ps, busy=lambda: False,
                            protect=lambda data, *_: data[::-1], release_trials=lambda: {}):
            t = live.Trial("T001")
            t.prepare("no-discovery", None)
            t.validate()
            extra = root / "Stock Game/test.ini"
            extra.write_bytes(b"unexpected")
            with self.assertRaisesRegex(ValueError, "Installed inputs changed"):
                t.validate()
            extra.unlink()
            t.validate()
            protected = [rec for rec in live.read(t.d / "register.json") if rec["path"] == str(classification)]
            self.assertEqual(len(protected), 1)
            prior_cache = Path(protected[0]["backup"])
            self.assertEqual(stamp(prior_cache), stamp(classification))
            classification.write_bytes(classification.read_bytes() + b"x" * 190)
            with self.assertRaisesRegex(ValueError, "PGLite cache"):
                t.validate()
            classification.write_bytes(prior_cache.read_bytes())
            os.utime(classification, ns=(prior_cache.stat().st_atime_ns, prior_cache.stat().st_mtime_ns))
            self.assertEqual((t.pair / live.PAIR[1]).read_bytes(), b"DiscoverRoots=0\n")
            (t.clone / "saves/Sample.ess").write_bytes(b"modified clone")
            with self.assertRaisesRegex(ValueError, "Clone save set differs"):
                t.validate()
            record(t.d / "starting.json", {})
            record(t.d / "launch.json", {"mo": 100})
            mo_log.write_bytes(b"[2024-12-23 08:15:34.567 I] [RootBuilder] Clear complete!\n")
            skse.write_bytes(b"generated")
            (root / "logs/usvfs-test.log").write_bytes(b"new log")
            cache.write_bytes(b"update")
            classification.write_bytes(classification.read_bytes() + b"x" * 190)
            plugin.write_bytes(b"runtime change")
            os.utime(ime, ns=(original_ime[1], original_ime[1] + 10000000000))
            ini.write_bytes(b"selected_profile=@ByteArray(Boost QA T001)\nEndorseAll\\launchCount=10\n")
            # A log that stays changed may not pass as restored.
            with patch.object(live, "restore_file"), self.assertRaisesRegex(ValueError, "Diagnostic drift"):
                t.recover()
            with patch.object(t, "restore_runtime", side_effect=RuntimeError("power failure")):
                with self.assertRaisesRegex(RuntimeError, "power failure"):
                    t.recover()
            self.assertFalse(released)
            t.snapshot("inspect")
            pristine = prior_cache.read_bytes()
            prior_cache.write_bytes(b"broken")
            with self.assertRaisesRegex(ValueError, "Bad backup"):
                t.recover()
            self.assertFalse(released)
            prior_cache.write_bytes(pristine)
            # Another file in the game folder may not pass as restored.
            extra.write_bytes(b"left behind")
            with self.assertRaisesRegex(ValueError, "Installed layout"):
                t.recover()
            extra.unlink()
            self.assertFalse(released)
            earlier = t.d.with_name("T000") / "held/profile/saves"
            earlier.mkdir(parents=True)
            shutil.copy2(profile / "saves/Sample.skse", earlier)
            shutil.copy2(profile / "saves/Sample.ess", earlier)
            record(earlier.parents[2] / "saves-restored.json", {})
            # The lock stays, so the recovery runs again. It may not take the saves on trust.
            refused.append(True)
            with self.assertRaisesRegex(ValueError, "Lease not released"):
                t.recover()
            save = profile / "saves/Sample.ess"
            when = save.stat().st_mtime_ns
            save.write_bytes(b"lost")
            with patch.object(t, "snapshotting", return_value=contextlib.nullcontext()), \
                 self.assertRaisesRegex(live.save_guard.GuardError, "mismatch"):
                t.recover()
            save.write_bytes(b"save")
            os.utime(save, ns=(when, when))
            refused.clear()
            t.recover()
            kept = t.d / "held/profile/saves"
            self.assertTrue(os.path.samefile(kept / "Sample.skse", earlier / "Sample.skse"))
            self.assertEqual((kept / "Sample.ess").read_bytes(), b"modified clone")
            for path in [*(profile / "saves").iterdir(), *Path(live.read(t.d / "recovery-saves.json")["path"]).iterdir()]:
                self.assertEqual(path.stat().st_nlink, 1)
            self.assertEqual((t.d / "held" / prior_cache.name).read_bytes(), pristine + b"x" * 190)
            self.assertEqual(len(released), 1)
            self.assertIn("-Restored", released[0])
            self.assertEqual(baseline, original())
            self.assertEqual(stamp(ime), original_ime)
            self.assertFalse(t.overlay.exists() or t.clone.exists())

            # A trial that fails before its folders go live reports that failure and gives the lock back.
            stopped = live.Trial("T002")
            lock["profile"] = stopped.profile
            with patch.object(stopped, "register", side_effect=RuntimeError("no register")):
                with self.assertRaisesRegex(RuntimeError, "no register"):
                    stopped.prepare("no-discovery", None)
            self.assertEqual(len(released), 2)
            self.assertEqual(baseline, original())

            # Somebody edits an installed file after its backup. The trial may not start, and the edit stays.
            edited = live.Trial("T003")
            lock["profile"] = edited.profile
            edited.prepare("no-discovery", None)
            edited.check_backups()
            with patch.object(edited, "settle", return_value=0), \
                 patch.object(live, "memory", return_value=dict(headroom=64 * 1024**3)):
                plugin.write_bytes(b"edited")
                ime.unlink()
                with self.assertRaisesRegex(ValueError, "Changed after its backup: mods/Sample"):
                    edited.start()
            self.assertEqual(len(live.read(edited.d / "others.json")), 2)
            self.assertFalse((edited.d / "starting.json").exists())
            edited.recover()
            self.assertEqual(plugin.read_bytes(), b"edited")
            self.assertFalse(ime.exists())
            self.assertEqual(len(released), 3)

    def test_a_difference_after_the_menu_fails_the_trial(self):
        name = "ActiveStartupSuite.Loader.log"
        menu = "[InlinedModLookupFast] [kDataLoaded] calls=9 checks=9 mismatches=0 active=1\n"
        row = "[ActiveEffectCompareFast] [kPostLoadGame] calls=9 checks=9 mismatches=%d active=1\n"
        game = SimpleNamespace(pid=7, create_time=lambda: 1000)
        (self.d / "skse64.log").write_bytes(b"")

        def play(tag, final):
            t = object.__new__(live.Trial)
            t.d, t.comparison = self.d / tag, None
            for folder in ("logs", "held"):
                (t.d / folder).mkdir(parents=True)
            record(t.d / "plan.json", {"mode": "installed"})
            record(t.d / "arrival.json", {})

            def measure(*_):
                record(t.d / "metrics.json", dict(mo_to_event_sec=50, cpu=1, oar_skipped=0))
                record(t.d / "timing.json", dict(mo_to_ready_sec=55))
                if final is not None:
                    (t.d / "logs" / name).write_text(menu)

            def recover():
                if final is not None:
                    live.final_log(t.d, name).write_text(menu + final)
                record(t.d / "crashes.json", [])
                record(t.d / "exit.json", {"pid": 7, "code": 0})
                record(t.d / "released.json", {})
            with patch.object(t, "start", return_value=game), patch.object(t, "measure", side_effect=measure), \
                 patch.object(t, "first_load"), patch.object(t, "recover", side_effect=recover), \
                 patch.object(live, "busy", return_value=False), patch.object(live, "LOGS", self.d), \
                 patch("startup.dispatch.observe.capture"), patch("startup.dispatch.analyze.intervals", return_value=[]):
                t.run()
            return (t.d / "complete.json").is_file()

        self.assertTrue(play("T001", row % 0))
        self.assertTrue(play("T002", None))  # A trial without the core has no such log.
        with self.assertRaisesRegex(ValueError, "ActiveEffectCompareFast"):
            play("T003", row % 1)
        self.assertFalse((self.d / "T003/complete.json").exists())

    def test_a_record_is_complete_or_absent(self):
        path = self.d / "sample.json"
        with patch.object(os, "rename", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            record(path, {"a": 1})
        self.assertFalse(path.exists())
        record(path, {"a": 2})
        with self.assertRaises(FileExistsError):
            record(path, {"a": 3})
        self.assertEqual(live.read(path), {"a": 2})


    def test_series_counts_every_attempt_and_resets_on_changed_inputs(self):
        from startup.suite.harness.series import evaluate

        good = dict(valid=True, group="A", world="baseline", under60=True)
        self.assertEqual(evaluate([dict(good, world=str(i)) for i in range(5)]), (1, 1))
        other = dict(good, group="B")
        failed = dict(valid=False, under60=False)
        self.assertEqual(evaluate([good] * 5), (5, 5))
        runs = [dict(good, low_load=True)] * 4 + [dict(good, low_load=False)]
        self.assertEqual(evaluate(runs), (5, 5))
        self.assertEqual(evaluate(runs, low_load=True), (4, 0))
        self.assertEqual(evaluate([good] * 4 + [failed] + [good] * 2), (4, 2))
        self.assertEqual(evaluate([good] * 3 + [other] * 4), (4, 4))
        self.assertEqual(evaluate([good] * 4 + [dict(good, under60=False)]), (4, 0))

    def test_legacy_rdf_exception_does_not_change_timed_pair(self):
        from startup.suite.harness import series
        key = "mods/Test/SKSE/Plugins/PGLite/cache/classification.bin"
        inv = {"mods/Test/x.esp": [1, 2], key: [3, 4, "a"]}
        with patch.object(series, "assets", return_value=inv):
            before = series.asset_signature(self.d)
            old = series.asset_signature(self.d, legacy_rdf=True)
            inv[key] = [3, 4, "b"]
            self.assertNotEqual(before, series.asset_signature(self.d))
            self.assertEqual(old, series.asset_signature(self.d, legacy_rdf=True))
            inv["mods/Test/x.esp"] = [3, 4]
            self.assertNotEqual(old, series.asset_signature(self.d, legacy_rdf=True))


    def test_timeout_before_connection_leaves_recovery_and_no_quit(self):
        t = self.t
        t.tag = "T003"
        t.lock = Path("lock")
        t.key = self.d / "key"
        t.key.write_bytes(b"owned")
        record(self.d / "plan.json", {"mode": "installed"})
        record(self.d / "launch.json", {"pid": 500})
        with patch.object(t, "start", side_effect=TimeoutError("No connection")), \
             patch.object(live, "busy", return_value=True), patch.object(t, "own"), \
             patch.object(t, "quit") as quit_game, patch.object(t, "recover") as recover, \
             patch.object(live, "protect", side_effect=lambda data, *_: data), \
             patch.object(live, "ps", return_value={"renewed": True}) as ps:
            with self.assertRaises(TimeoutError):
                t.run()
            self.assertEqual(ps.call_args.args[1], "renew")
            self.assertEqual(live.read(self.d / "manual-recovery.json")["pid"], 500)
            quit_game.assert_not_called()
            recover.assert_not_called()

    def test_missing_confirmation_requires_both_exact_master_set_and_dialog_and_never_retries(self):
        from startup.suite.harness.installed_guard import WARNING
        prompt = dict(messageBoxOpen=True, bodyText=WARNING, buttons=["네", "아니오"])
        menu = dict(messageBoxOpen=True, openMenus=["Main Menu", "MessageBoxMenu"])
        t = self.t
        calls = []

        def api(tool, **args):
            self.assertEqual(tool, "menu")
            if args["action"] == "describe":
                return prompt.copy()
            calls.append(args)
            raise TimeoutError("lost response")

        with patch.object(t, "probe", return_value=menu), patch.object(t, "api", side_effect=api), \
             patch.object(t, "check_isolated_load", return_value=set()) as masters:
            with self.assertRaisesRegex(ValueError, "Different missing"):
                t.confirm_missing()
            masters.return_value = live.MISSING
            for body, buttons in [(WARNING + "!", ["네", "아니오"]), (WARNING, ["아니오", "네"])]:
                prompt.update(bodyText=body, buttons=buttons)
                with self.assertRaisesRegex(ValueError, "Unexpected prompt"):
                    t.confirm_missing()
            self.assertFalse(calls)
            prompt.update(bodyText=WARNING, buttons=["네", "아니오"])
            with self.assertRaises(TimeoutError):
                t.confirm_missing()
            with self.assertRaises(FileExistsError):
                t.confirm_missing()
            self.assertEqual(calls, [dict(action="accept", index=0)])

    def test_skyrim_se_missing_masters(self):
        import struct
        try:
            import lz4.block
        except ImportError:
            self.skipTest("LZ4 only needed for the installed Skyrim save trial")
        ess = self.d / "test.ess"
        (self.d / "plugins.txt").write_text("*demo.esp\n")
        (self.d / "Skyrim.ccc").write_text("Implicit.esl\n")

        def table(entries, fmt):
            result = struct.pack(fmt, len(entries))
            for name in entries:
                result += struct.pack("<H", len(name)) + name
            return result

        masters = table([b"Skyrim.esm", b"Demo.esp", b"Lost.esp"], "<B") + table([b"Implicit.esl"], "<H")
        body = struct.pack("<BI", 78, len(masters)) + masters
        compressed = lz4.block.compress(body, store_size=False)
        header = struct.pack("<I", 12) + bytes(38) + struct.pack("<IIH", 1, 1, 2)
        data = (b"TESV_SAVEGAME" + struct.pack("<I", len(header)) + header + bytes(4)
                + struct.pack("<II", len(body), len(compressed)) + compressed)
        ess.write_bytes(data)
        self.assertEqual(live.missing_plugins(ess, self.d, self.d), {"lost.esp"})
        self.assertEqual(ess.read_bytes(), data)
        ess.write_bytes(data[:-1])
        with self.assertRaisesRegex(ValueError, "Invalid ESS block"):
            live.missing_plugins(ess, self.d, self.d)


    def test_inventory_report_explains_mismatch_without_paths(self):
        import gzip
        import json
        from startup.suite.harness.series import changes

        start, end = self.d / "T001", self.d / "T002"
        for folder, entries in [
                (start, {"mods/A/m.HKX": [1, 5], "mods/A/f.nif": [1, 5],
                         "mods/A/u.dll": [2, 8], "logs/x.log": [1, 2]}),
                (end, {"mods/A/m.HKX": [1, 6], "mods/A/f.nif": [3, 6], "mods/B/a.esp": [7, 3]})]:
            folder.mkdir()
            with gzip.open(folder / "before.gz", "wt", encoding="utf-8") as f:
                json.dump(entries, f)
        self.assertEqual(changes(start, start), [])
        self.assertEqual(changes(start, end), [
            dict(action=k, extension=e, count=1) for k, e in
            [("added", ".esp"), ("metadata", ".hkx"), ("removed", ".dll"), ("size", ".nif")]])

    def test_group_detects_changed_animation_inventory_and_distinguishes_menu_diagnostics(self):
        import gzip
        import json
        from startup.suite.harness.series import asset_signature, attempt

        def signature(items):
            with gzip.open(self.d / "before.gz", "wt", encoding="utf-8") as stream:
                json.dump(items, stream)
            return asset_signature(self.d)
        key = "mods/A/Meshes/Actors/Example.hkx"
        initial = signature({key: [100, 1234]})
        self.assertEqual(initial, signature({"logs/x.log": [1, 2], key: [100, 1234]}))
        self.assertNotEqual(initial, signature({key: [100, 1235]}))
        self.assertNotEqual(initial, signature({key: [100, 1234], "overwrite/meshes/x.json": [1, 2]}))
        self.assertNotEqual(initial, signature({key: [100, 1234], "mods/A/Archive.BSA": [3, 4]}))
        self.assertNotEqual(signature({key: [100, 1234], live.SMART_TALK: [3, 4, "a"]}),
                            signature({key: [100, 1234], live.SMART_TALK: [3, 4, "b"]}))
        for changed in ("mods/A/X.esp", "mods/A/X.esl", "mods/A/X.esm", "mods/A/SKSE/Plugins/X.toml",
                        "mods/A/SKSE/Plugins/SkyPatcher/x.ini", "overwrite/X_DISTR.ini", "mods/A/scripts/X.pex",
                        "mods/A/SKSE/Plugins/X.DLL", "overwrite/X_KID.ini"):
            with self.subTest(changed=changed):
                self.assertNotEqual(signature({key: [100, 1234], changed: [3, 4]}),
                                    signature({key: [100, 1234], changed: [6, 7]}))
        record(self.d / "diagnostic-backup.json", {"cache/fonts.bin": ["hash", 1234, 100]})
        self.assertNotEqual(initial, signature({key: [100, 1234]}))
        record(self.d / "starting.json", {"requested": 1})
        record(self.d / "menu-only.json", {"under60": True})
        row = attempt(self.d)
        self.assertEqual(row["mode"], "menu-only")
        self.assertFalse(row["valid"])

    def test_formal_series_requires_live_stock_winner_and_integrated_probe(self):
        from startup.suite.harness.series import stock_result
        (self.d / "logs").mkdir()
        result = ("RDF_PROBE installed=1 audit=false\nRDF_RESULT calls=4 hits=2 released=2 missing=1 "
                  "empty=1 other=0 different=0 invalid=0 paths=1111222233334444 decisions=0123456789abcdef")
        log = self.d / "logs/ActiveStartupSuite.log"
        log.write_text(result)
        expected = live.check_probe(result, "rdf-full")
        layout = {"plugins": {"raceswapper.dll": "original"}}
        for key, item in (("plan", {"mode": "rdf-full"}), ("stock", {"hash": "original"}),
                          ("session", {"gameProcessId": 8}),
                          ("exit", {"pid": 8, "code": 0}), ("race-winner", {"pid": 8, "sha256": "original"}),
                          ("rdf-reference", {"reference": "T001", "expected": expected}),
                          ("rdf-result", expected), ("stock-menu", {"prior": "T002"})):
            record(self.d / (key + ".json"), item)
        stock_result(self.d, layout)
        with self.assertRaises(ValueError):
            stock_result(self.d, {"plugins": {"raceswapper.dll": "private"}})
        for invalid in ("RDF_PROBE skipped=no_unique_expression", result.replace("hits=2", "hits=1"),
                        result.replace("decisions=0", "decisions=f")):
            log.write_text(invalid)
            with self.assertRaises(ValueError):
                stock_result(self.d, layout)

    def test_thread_diagnostic_can_never_contribute_to_streak(self):
        from startup.suite.harness.series import attempt
        record(self.d / "starting.json", {"diagnostic": True, "requested": 1})
        record(self.d / "complete.json", {"under60": True})
        row = attempt(self.d)
        self.assertEqual(row["mode"], "diagnostic")
        self.assertFalse(row["valid"])

    def test_only_current_process_and_true_wait_reason_are_kept(self):
        from startup.suite.harness.wait_chain import _PROCESS, _THREAD, _threads
        other = _PROCESS.pack(336, 1, 23) + _THREAD.pack(23, 3, 8, 8, 1, 5, 6)
        a = _THREAD.pack(11, 12, 9, 8, 4, 2, 6)
        b = _THREAD.pack(11, 15, 7, 6, 77, 5, 37)
        buf = other + _PROCESS.pack(0, 2, 11) + a + b
        result = _threads(buf, len(buf), 11)
        self.assertEqual(set(result), {12, 15})
        self.assertIsNone(result[12]["wait"])
        self.assertEqual(result[15]["wait"], 37)
        self.assertEqual(result[15]["switches_raw"], 77)
        for invalid in (buf[:-1], _PROCESS.pack(1, 0, 11), _PROCESS.pack(0, 1, 11) + other[-80:]):
            with self.assertRaises(ValueError):
                _threads(invalid, len(invalid), 11)

    @unittest.skipUnless(os.name == "nt", "Windows thread diagnostics")
    def test_waiting_thread(self):
        import threading
        import time
        from startup.suite.harness.wait_chain import snapshot, observe, activity, _io_state
        event = threading.Event()
        thread = threading.Thread(target=event.wait, args=(5,))
        thread.start()
        try:
            time.sleep(.05)
            pid, tid = os.getpid(), thread.native_id
            import psutil
            self.assertEqual(snapshot(pid)[tid]["state"], 5)
            game = psutil.Process()
            before = game.io_counters().read_bytes
            item = activity(pid, {"worker": tid}, {tid: 1}, {tid: .25})
            self.assertLessEqual(before, item["process"]["read_bytes"])
            self.assertLessEqual(item["process"]["read_bytes"], game.io_counters().read_bytes)
            self.assertGreaterEqual(item["process"]["hard_faults"], 0)
            self.assertIn("io_pending", item["jobs"]["worker"])
            self.assertEqual(item["top"][0]["delta"], .75)
            self.assertIn("query_error", _io_state(pid + 1, tid))
            self.assertEqual(observe(pid, tid)["chain"][0]["tid"], tid)
            self.assertIn("error", observe(pid + 1, tid))
        finally:
            event.set()
            thread.join()

    def test_transient_load_poll_retries_reads_only(self):
        from unittest.mock import Mock
        from startup.suite.harness.installed import BusyRead
        menu, state = dict(openMenus=['HUD Menu']), dict(playerLoaded=True)
        self.t.api = Mock(side_effect=[BusyRead(504), state, menu])
        with patch.object(live.time, "sleep"):
            self.assertEqual(self.t.poll_load(live.time.monotonic() + 10), (state, menu))
        self.assertEqual([x.args for x in self.t.api.call_args_list], [('inspect',), ('inspect',), ('menu',)])
        self.assertTrue((self.d / "load-retries.json").is_file())
        self.t.api = Mock(side_effect=ValueError("Ownership changed"))
        with self.assertRaisesRegex(ValueError, "Ownership"):
            self.t.poll_load(live.time.monotonic() + 10)
