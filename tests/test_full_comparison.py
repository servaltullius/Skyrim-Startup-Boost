import json
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from startup.suite.harness import installed
from startup.suite.harness.comparison import Comparison
from startup.suite.harness.series import formal_profile
from startup.suite.harness import oar_names


class SharedSession(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.runpath = patch.object(installed, "RUNS", self.root)
        self.runpath.start()
        self.addCleanup(self.runpath.stop)
        mock = patch.object(installed, "ps")
        self.ps = mock.start()
        self.addCleanup(mock.stop)
        self.ps.side_effect = [{"acquired": True, "lock": {"id": "fake"}}, {"released": True}]
        self.session = Comparison("T201")

    def stage(self, tag):
        t = SimpleNamespace(tag=tag, profile="Boost QA T204", lock="test", d=self.root/tag)
        t.lease = self.session.begin(t)
        t.d.mkdir()
        for f in ("saves-before", "saves-restored"):
            (t.d / (f + ".json")).write_text('{"files":{"test":1}}')
        (t.d / "restored.json").write_text('{"changed":[],"added":[]}')
        return t

    def test_quiet_window_rejects_bursts_but_keeps_launch_threshold(self):
        values = iter([1, 1, 1, 4.5, 1.5, 1.5, 1.5, 1.5])
        self.assertEqual(8, installed.quiet_window(False, lambda: next(values))["samples"])
        self.assertEqual(4, installed.quiet_window(True, lambda: 2.5)["samples"])
        with patch("builtins.print"), self.assertRaises(ValueError):
            installed.quiet_window(False, lambda: 1.6)

    def test_four_restorations_one_release(self):
        for tag in self.session.tags:
            t = self.stage(tag)
            with self.assertRaises(ValueError):
                self.session.begin(t)
            self.session.complete(t)
            self.assertTrue(installed.was_restored(t.d, self.session))
            self.assertFalse(installed.was_restored(t.d))
            self.assertFalse(installed.was_restored(t.d, Comparison("T201")))
        self.session.close()
        self.assertEqual(["acquire", "release"], [c.args[1] for c in self.ps.call_args_list])
        for folder in self.session.done:
            self.assertTrue(installed.was_restored(folder))
            self.assertFalse(self.session.restored(folder))

    def test_unrestored_never_releases(self):
        t = self.stage("T201")
        (t.d / "restored.json").write_text(json.dumps({"changed": ["drift"], "added": []}))
        with self.assertRaises(ValueError):
            self.session.complete(t)
        with self.assertRaises(RuntimeError):
            self.session.close()
        self.assertEqual(1, self.ps.call_count)
        self.assertFalse(installed.was_restored(t.d, self.session))

    def test_refuse_reuse_and_out_of_order(self):
        with self.assertRaises(ValueError):
            self.stage("T202")
        (self.root / "T204").mkdir()
        with self.assertRaises(ValueError):
            self.stage("T201")
        self.ps.assert_not_called()

    def test_consecutive_formal_profile(self):
        c = Comparison("T201", 10)
        self.assertEqual(("T204", "T213"), (c.tags[3], c.last))
        for attempts in (0, 11):
            with self.assertRaises(ValueError):
                Comparison("T201", attempts)
        with self.assertRaises(ValueError):
            Comparison("T988", 10)
        for tag in ("T203", "T204", "T213", "T214"):
            d = self.root / tag
            d.mkdir()
            (d/"comparison.json").write_text('{"first":"T201","last":"T213"}')
            (d/"comparison-restored.json").write_text('{"time":1,"last":"T213"}')
            (d/"released.json").write_text('{"time":2,"comparison":"T204"}')
            with self.assertRaises(ValueError):
                formal_profile(d)
            (d/"released.json").write_text('{"time":2,"comparison":"T213"}')
            if tag in ("T204", "T213"):
                self.assertEqual("Boost QA T213", formal_profile(d))
            else:
                with self.assertRaises(ValueError):
                    formal_profile(d)

    def test_rollover_preserves_compatibility_checks(self):
        self.assertEqual(16, oar_names.patch("[I] ActiveStartupSuite v1-2-3-0"))
        self.assertEqual(15, oar_names.patch("[I] ActiveStartupSuite v1-2-2-15"))
        self.assertGreaterEqual(oar_names.patch("[I] ActiveStartupSuite v1-2-3-1"), 15)
        for tag in ("1-2-3-2", "1-2-4-0", "1-2-2-16", "1-2-3-1-rc1"):
            with self.assertRaises(ValueError):
                oar_names.patch("[I] ActiveStartupSuite v" + tag)

    def test_resume_uses_all_three_previous_controls(self):
        with self.assertRaises(ValueError):
            Comparison("T210", 5, "T208")
        c = Comparison("T210", 5, "T201")
        self.assertEqual(["T201", "T202", "T203"], c.controls)
        self.assertEqual(("T210", "T214"), (c.tags[0], c.last))
        d = self.root / c.tags[0]
        d.mkdir()
        (d/"comparison.json").write_text('{"control":"T201","first":"T210","last":"T214"}')
        (d/"comparison-restored.json").write_text('{"time":1,"last":"T214"}')
        (d/"released.json").write_text('{"time":2,"comparison":"T214"}')
        (d/"rdf-reference.json").write_text('{"reference":"T201"}')
        (d/"plan.json").write_text('{"name_reference":"T202"}')
        (d/"stock-menu.json").write_text('{"prior":"T203"}')
        self.assertEqual("Boost QA T214", formal_profile(d))
        (d/"stock-menu.json").write_text('{"prior":"T204"}')
        with self.assertRaises(ValueError):
            formal_profile(d)
