"""The OAR runner prepares at most one new profile after real recovery."""
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from startup.suite.harness import oar_compare as run
from startup.suite.harness.installed_guard import record


class Comparison(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory()))
        stack.enter_context(patch.object(run, "RUNS", self.root))
        stack.enter_context(patch.object(run.shutil, "disk_usage", return_value=Mock(free=100 * 2**30)))
        (self.root / run.PAIR[0]).write_bytes(b"known build")
        self.dll = run.sha(self.root / run.PAIR[0])
        self.trials = {}
        for tag, (mode, ref, scan, audit) in run.sequence("T046").items():
            folder = self.root / tag
            folder.mkdir()
            record(folder / "plan.json", dict(mode=mode, name_scan=scan, name_reference=audit,
                                              archive_scan=None, suite={run.PAIR[0]: self.dll}))
            if ref:
                record(folder / "rdf-reference.json", {"reference": ref})
            self.trials[tag] = Mock(tag=tag, d=folder)
        stack.enter_context(patch.object(run, "Trial", side_effect=self.trials.__getitem__))

    def step(self, tag="T046", action="run"):
        run.step("T046", tag, action, self.root, self.dll)

    def test_new_name_audit_without_reusing_failed_evidence(self):
        plan = run.sequence("T046", "T048")
        self.assertEqual(list(plan), ["T046", "T048", "T049", "T050", "T051", "T052"])
        self.assertEqual(plan["T049"], ("rdf-full", "T046", "on", "T048"))
        for invalid in ("T045", "T046", "T996", "T12", "../x"):
            with self.assertRaises(ValueError):
                run.sequence("T046", invalid)

    def test_requires_real_release_and_valid_results(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.step()
        self.trials["T047"].prepare.assert_not_called()
        self.trials["T046"].run.side_effect = ValueError("crash")
        with self.assertRaisesRegex(ValueError, "crash"):
            self.step()
        self.trials["T047"].prepare.assert_not_called()

    def test_one_handoff_no_second_launch(self):
        with patch.object(run, "result", return_value={}):
            self.step()
            self.trials["T046"].run.assert_called_once_with(menu_only=True, diagnostic=True)
            self.trials["T047"].prepare.assert_called_once_with("rdf-full", self.root, "T046", "audit", None)
            self.trials["T047"].run.assert_not_called()
            self.step("T047")
            self.trials["T048"].prepare.assert_called_once_with("rdf-full", self.root, "T046", "on", "T047")
            self.trials["T048"].run.assert_not_called()

    def test_no_advance_if_wrong_plan_or_build(self):
        for tag in ("T052", "T045", "X046"):
            with self.assertRaises(ValueError):
                self.step(tag)
        with self.assertRaises(ValueError):
            run.sequence("T995")
        with self.assertRaises(ValueError):
            run.check_plan(self.root / "T047", run.sequence("T046")["T048"], self.dll)
        (self.root / run.PAIR[0]).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.step()
        self.trials["T046"].run.assert_not_called()

    def test_stop_at_first_weak_pair(self):
        def result(d, stock):
            return dict(project_ms=6000 if d.name == "T048" else 6700, launch_cpu=1, menu_cpu=2)
        with patch.object(run, "result", side_effect=result):
            self.step("T049")
        self.trials["T050"].prepare.assert_not_called()
