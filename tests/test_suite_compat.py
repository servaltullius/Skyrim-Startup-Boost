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
