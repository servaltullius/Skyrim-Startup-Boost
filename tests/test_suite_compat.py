import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from startup.suite.harness import compat, installed


def sample(audit=False):
    return "\n".join(
        f"[I] SUITE_COMPAT feature={name} route={route} image=0000000f-00004000 "
        + ("state=verified reason=audit checked=22 used=0" if audit else
           "state=active reason=applied checked=5 used=17") + " different=0"
        for name, route in compat.ROUTES.items()
    )


class SuiteCompatibility(unittest.TestCase):
    def test_rc4_requires_dedicated_mod_work(self):
        from startup.suite.harness.check_runtime import check_rc_routes, RC4, RC3
        def line(name, route):
            if name in ('Modex', 'PhotoMode', 'KID'):
                result = 'state=active reason=applied checked=2 used=8 different=0'
            else:
                result = 'state=native reason=missing checked=0 used=0 different=0'
            return f'[I] SUITE_COMPAT feature={name} route={route} image=12345678-00001234 {result}'
        routes = dict(compat.ROUTES, PhotoMode='wic_icons', KID='plugin_filter')
        suite = '\n'.join([line(k, v) for k, v in routes.items()] + ['MODEX_CELLS installed=1'])
        check_rc_routes(suite, 'prev', 'combined', RC4)
        for old, new in [('checked=2', 'checked=0'), ('used=8', 'used=0'), ('different=0', 'different=1'),
                         ('wic_icons', 'wic'), ('plugin_filter', 'cell_stream'), ('reason=applied', 'reason=sample')]:
            with self.assertRaises(ValueError):
                check_rc_routes(suite.replace(old, new), 'prev', 'combined', RC4)
        with self.assertRaises(ValueError):
            check_rc_routes(suite, 'prev', 'combined', RC3)
        with self.assertRaises(ValueError):
            check_rc_routes(suite + '\n' + line('KID', 'plugin_filter'), 'prev', 'combined', RC4)

    def test_loader_update_report_only_counts_verified_startup(self):
        log = ("[BSStringPoolFast] SUMMARY at kDataLoaded: on, CI (hits 10), CS (hits 2), checks 7, MISMATCHES 0\n"
               "[PluginFileMap] SUMMARY at kDataLoaded: on, reads 2, checks 2, MISMATCHES 0, pageErrors 0, iatTamper 0\n"
               "[DynamicCastCache] SUMMARY at kDataLoaded: on, hits ~21, checks 4, MISMATCHES 0\n"
               "[DynamicCastCache] SUMMARY at kPostLoadGame: OFF, hits ~29, checks 9, MISMATCHES 0")
        rows = compat.loader_decisions(log)
        self.assertTrue(all(v.startswith("active ") for v in rows.values()))
        self.assertIn("hits=12", rows["BSStringPoolFast"])
        self.assertIn("hits=21", rows["DynamicCastCache"])
        for old, new, status in (("reads 2", "reads 0", "unused"), ("checks 2", "checks 0", "unverified"),
                                 ("iatTamper 0", "iatTamper 1", "error"), ("pageErrors 0", "", "incomplete"),
                                 ("MISMATCHES 0", "MISMATCHES 9", "error"), ("on,", "OFF,", "inactive"),
                                 ("kDataLoaded", "kSaveGame", "unreported")):
            prior = log.replace(old, new)
            self.assertTrue(compat.loader_decisions(prior)["PluginFileMap"].startswith(status))
            report = list(compat.update_report("", loader=log, previous_loader=prior))
            self.assertIn(status, report[-5])
        with self.assertRaises(ValueError):
            compat.loader_decisions(log + "\n" + log)

    def test_every_loader_module_can_report_a_difference(self):
        fine = ("[PluginFileMap] SUMMARY at kPostLoadGame: on, checks 4, MISMATCHES 0, pageErrors 0, iatTamper 0,\n"
                "[ActiveEffectCompareFast] [kPostLoadGame] calls=10 checks=10 mismatches=0 active=1\n"
                "[FormArray718BatchReverse] [kDataLoaded] calls=9 batched=8 rotates=7 anomalies=0 active=1")
        self.assertIsNone(compat.LOADER_ERROR.search(fine))
        for part in ("MISMATCHES 0", "pageErrors 0", "iatTamper 0", "mismatches=0", "anomalies=0"):
            wrong = fine.replace(part, part[:-1] + "2")
            self.assertEqual(len(compat.loader_errors(wrong)), 1, part)
            self.assertTrue(any(row.startswith("loader error") for row in compat.update_report("", loader=wrong)), part)
        self.assertFalse(any(row.startswith("loader error") for row in compat.update_report("", loader=fine)))

    def test_full_rejects_text_even_if_unused(self):
        row = "[I] SUITE_TEXT feature=Modex state=unused checked=0 used=0 different=0 restored=1"
        for dll in (installed.RC2_DLL, installed.RC4_DLL):
            with self.subTest(dll=dll[:8]):
                with self.assertRaisesRegex(ValueError, "alternative path"):
                    installed.full_profile_result(row, "", dll=dll)
                with self.assertRaisesRegex(ValueError, "text path"):
                    installed.image_result(row, False, dll=dll)
                with self.assertRaisesRegex(ValueError, "loader evidence"):
                    installed.full_profile_result("", "", dll=dll)

    def test_an_rc_image_audit_needs_the_shared_loader_evidence(self):
        for dll in (installed.RC2_DLL, installed.RC4_DLL):
            with self.subTest(dll=dll[:8]), TemporaryDirectory() as tmp:
                prior = Path(tmp)
                (prior / "logs").mkdir()
                (prior / "winner.json").write_text(json.dumps({installed.PAIR[0]: dll}), "utf-8")
                for name in ("ActiveStartupSuite.log", "ActiveStartupSuite.Loader.log"):
                    (prior / "logs" / name).write_text("", "utf-8")
                with self.assertRaisesRegex(ValueError, "loader evidence"):
                    installed.audited_images(prior, "2560x1440")

    def test_the_game_and_crdw_each_report_who_read_the_folders(self):
        row = ("[I] SUITE_COMPAT feature={} route=FindFirstFileA image=00000000-00000000 state={} reason={} "
               "checked={} used={} different=0").format
        mod, game = row("CRDW", "native", "missing", 0, 0), row("FolderLists", "active", "applied", 159, 19153)
        rows = compat.decisions(mod + "\n" + game)
        self.assertEqual((rows["CRDW"]["state"], rows["FolderLists"]["state"]), ("native", "active"))
        self.assertEqual(compat.decisions(row("FolderLists", "native", "no_eligible_input", 0, 0))["FolderLists"]["used"], 0)
        for bad in (game + "\n" + game, game.replace("FindFirstFileA", "versiondb"), game.replace("active", "native")):
            with self.assertRaises(ValueError):
                compat.decisions(bad)

    def test_optional_text_route_is_separate_and_validated(self):
        from startup.suite.harness.check_runtime import check_text_routes
        row = ("[I] SUITE_TEXT feature=Modex state=active checked=3 used=5 "
               "different=0 restored=1")
        photo = row.replace("Modex", "PhotoMode")
        check_text_routes("", "before")
        check_text_routes(row, "after")
        check_text_routes(row + "\n" + photo, "combined")
        from startup.suite.package_nexus import RC3
        kid = row.replace("Modex", "KID")
        check_text_routes("\n".join((row, photo, kid)), "combined", RC3)
        idle = "[I] SUITE_TEXT feature=KID state=unused checked=0 used=0 different=0 restored=1"
        check_text_routes("\n".join((row, photo, idle)), "combined", RC3)
        for bad_kid in (idle.replace("unused", "unavailable"), idle.replace("restored=1", "restored=0")):
            with self.assertRaises(ValueError):
                check_text_routes("\n".join((row, photo, bad_kid)), "combined", RC3)
        with self.assertRaises(ValueError):
            check_text_routes("\n".join((row, photo, kid)), "combined")
        with self.assertRaises(ValueError):
            check_text_routes(kid, "before", RC3)
        with self.assertRaises(ValueError):
            check_text_routes("\n".join((row, photo)), "combined", RC3)
        self.assertEqual({}, compat.decisions(row))
        self.assertIn("text state=active", list(compat.update_report(row))[-1])
        self.assertIn("text unreported was=active", list(compat.update_report("", row))[-1])
        for bad in (row + "\n" + row, row.replace("active", "verified"), row.replace("used=5", "used=0"),
                    row.replace("checked=3", "checked=0"), row.replace("different=0", "different=1"),
                    row.replace("restored=1", "restored=0"), row.replace("Modex", "Unknown"), row[:-1]):
            with self.assertRaises(ValueError):
                compat.text_decisions(bad)
        for state, fields in (("verified", "checked=2 used=0 different=0 restored=1"),
                              ("unused", "checked=0 used=0 different=0 restored=1"),
                              ("unavailable", "checked=0 used=0 different=0 restored=1"),
                              ("mismatch", "checked=3 used=1 different=1 restored=1"),
                              ("error", "checked=3 used=1 different=0 restored=0")):
            line = f"[I] SUITE_TEXT feature=Modex state={state} {fields}"
            self.assertEqual(compat.text_decisions(line)["Modex"]["state"], state)
            with self.assertRaises(ValueError):
                check_text_routes(line, "after")
        for text, mode in ((row, "before"), (row, "combined"), ("", "after"), (photo, "after")):
            with self.assertRaises(ValueError):
                check_text_routes(text, mode)
        with self.assertRaises(ValueError):
            compat.check_full(sample() + "\n" + row, "on")

    def test_updated_profile_needs_verified_shared_work(self):
        from startup.suite.harness.check_runtime import check_shared_work
        text = ("[BSStringPoolFast] SUMMARY at kDataLoaded: on, CI 30 (hits 23), checks 7, MISMATCHES 0\n"
                "[PluginFileMap] SUMMARY at kPostLoadGame: on, reads 2, checks 2, MISMATCHES 0\n"
                "[DynamicCastCache] SUMMARY at kPostLoadGame: OFF, hits ~21, checks 4, MISMATCHES 0")
        check_shared_work(text)
        for bad in (text.replace("reads 2", "reads 0"), text.replace("hits ~21", "hits ~0"),
                    text.replace("checks 7", "checks 0"), text.replace("MISMATCHES 0", "MISMATCHES 1"),
                    text.split("\n", 1)[1], text + "\n" + text):
            with self.assertRaises(ValueError):
                check_shared_work(bad)

    def test_release(self):
        for audit in (True, False):
            log = sample(audit)
            self.assertEqual(8, len(compat.check_full(log, "audit" if audit else "on")))
            for bad in (log + "\n" + log, log.split("\n", 1)[1], log.replace("00004000", "00000000"),
                        log.replace("different=0", "different=1"), log.replace("svg", "wic"), ""):
                with self.assertRaises(ValueError):
                    compat.check_full(bad, "audit" if audit else "on")

    def test_isolation_and_changed_build(self):
        log = sample()
        after = "\n".join(line.replace("0000000f", "0000abcd")
                          .replace("active reason=applied checked=5 used=17", "native reason=unsupported checked=0 used=0")
                          if "Wheeler" in line else line for line in log.splitlines())
        result = compat.decisions(after)
        self.assertEqual("native", result["Wheeler"]["state"])
        self.assertEqual("active", result["PhotoMode"]["state"])
        changed = [r for r in compat.describe(after, log) if "image changed" in r]
        self.assertEqual(1, len(changed))
        self.assertIn("Wheeler", changed[0])
        self.assertIn("was=active", changed[0])
        with self.assertRaises(ValueError):
            compat.check_full(after, "on")
        self.assertEqual(8, sum("unreported" in line for line in compat.describe("")))

    def test_updates_include_fallback_and_missing_evidence(self):
        old = sample() + "\n[I] KID_INDEX installed=true audit=false\n[I] KID_DONE items=1042"
        new = ("[I] KID_INDEX skipped=absent_or_unsupported\r\n"
               "[I] SUITE_MODULE1 module=RaceModelProbe native=runtime_170104")
        report = list(compat.update_report(new, old))
        self.assertEqual(8, sum("unreported was=active" in line for line in report))
        self.assertIn("skipped=absent_or_unsupported", report[8])
        self.assertIn("KID_DONE items=1042", report[9])
        self.assertIn("native=runtime_170104", report[10])
        self.assertEqual(8 + len(compat.EXTRA), len(list(compat.update_report(sample()))))

    def test_se_and_full_update_paths(self):
        old = ("[I] OAR_PROJECTS installed=true audit=false\n[I] OAR_BATCH_START installed=1 audit=0\n"
               "[I] OAR_EXIT installed=true\n[I] CNO_WAIT installed=true\n[I] CNO_EXIT installed=true\n"
               "[I] FCL_COMPLETION installed=1 audit=0\n[I] FORM1 111 false 3")
        new = ("[I] OAR_PROJECTS skipped=absent_or_unsupported\n[I] CNO_WAIT skipped=not_loaded_or_unsupported\n"
               "[I] FCL_COMPLETION skipped=absent_or_unsupported\n[W] StartupForms idle: module identity")
        report = "\n".join(compat.update_report(new, old))
        for line in old.splitlines() + new.splitlines():
            self.assertIn(line[4:], report)
        self.assertRegex(report, r"OARBatch\s+unreported")
        self.assertRegex(report, r"OARExit\s+unreported")
        compass = "SUITE_MODULE1 module=CompassWait native=runtime_170104"
        self.assertEqual(compass, dict(compat.extra_evidence("[I] " + compass))["CNO"])
        self.assertNotIn("OAR_NAMES_SCAN", dict(compat.extra_evidence("[I] OAR_NAMES_SCAN installed=1"))["OARProjects"])

    def test_mismatch_and_cleanup(self):
        for state in ("error", "mismatch"):
            log = sample().replace("state=active", "state=" + state).replace("different=0", "different=1")
            self.assertEqual(state, compat.decisions(log)["PGLite"]["state"])
            with self.assertRaises(ValueError):
                compat.check_full(log, "on")

    def test_installed_provider(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "modlist.txt"
            for name in (installed.BASE, installed.FULL14, installed.FULL1231, installed.FULL1232):
                path.write_text("+" + name + "\n", encoding="utf-8-sig")
                self.assertEqual(name, installed.suite_name(root))
            for text in ("", "+" + installed.BASE + "\n+" + installed.FULL14,
                         "+" + installed.FULL14 + "\n+" + installed.FULL1231,
                         "+" + installed.FULL1231 + "\n+" + installed.BASE,
                         "+" + installed.FULL1232 + "\n+" + installed.FULL1231,
                         ("+" + installed.FULL14 + "\n") * 2):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    installed.suite_name(root)
        self.assertEqual(installed.FULL14_PAIR[installed.PAIR[1]],
                         installed.name_signature("on", "both", True, True, True, True, True))

    def test_installed_full_release(self):
        report = Path(__file__).resolve().parents[1] / "verification/suitePhase3/full1231.json"
        tested = json.loads(report.read_bytes())
        self.assertEqual(tested["suite"], installed.FULL_PAIRS[installed.FULL1231])
        self.assertEqual(tested["suite"][installed.PAIR[1]],
                         installed.name_signature("on", "both", True, True, True, True, True))

    def test_installed_test7_release(self):
        report = Path(__file__).resolve().parents[1] / "verification/suitePhase3/test7.json"
        self.assertEqual(json.loads(report.read_bytes())["suite"], installed.FULL_PAIRS[installed.FULL1232])
