import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from startup.suite.harness import save_guard


class SaveGuardTests(unittest.TestCase):
    def setUp(self):
        scratch = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(scratch)
        self.saves = self.root / "saves"
        self.saves.mkdir()
        self.original = self.saves / "private-old-name.ess"
        self.original.write_bytes(b"old")
        self.trial = self.root / "trial"
        self.trial.mkdir()
        self.delay = self.enterContext(patch.object(save_guard.time, "sleep"))

    def phase(self, phase, name=None):
        return save_guard.advance(phase, self.trial, self.saves, name)

    def write_pair(self):
        (self.saves / "new-slot.ess").write_bytes(b"ess")
        (self.saves / "new-slot.skse").write_bytes(b"skse")

    def test_normal_pair_and_restoration(self):
        self.phase("before", "new-slot")
        self.write_pair()
        evidence = self.phase("closed", "new-slot")
        self.delay.assert_called_once_with(1)
        self.assertEqual(
            {evidence["files"][key]["sha256"] for key in evidence["added"]},
            {hashlib.sha256(data).hexdigest() for data in (b"ess", b"skse")},
        )
        with self.assertRaisesRegex(save_guard.GuardError, "unexpected_added=2"):
            self.phase("restored")
        (self.saves / "new-slot.ess").unlink()
        (self.saves / "new-slot.skse").unlink()
        self.phase("restored")
        for path in self.trial.glob("*.json"):
            evidence = path.read_text(encoding="utf-8")
            self.assertNotIn("new-slot", evidence)
            self.assertNotIn("private-old-name", evidence)
            self.assertNotIn(str(self.saves), evidence)

    def test_no_new_save_trial(self):
        self.phase("before")
        self.assertEqual(self.phase("closed")["added"], [])
        self.phase("restored")

    def test_same_size_mutation_and_unexpected_addition(self):
        self.phase("before")
        self.original.write_bytes(b"bad")
        (self.saves / "extra.bak").write_bytes(b"unexpected")
        with self.assertRaisesRegex(save_guard.GuardError, "changed=1, unexpected_added=1"):
            self.phase("closed")
        self.assertFalse((self.trial / "saves-closed.json").exists())

    def test_partial_and_empty_pair(self):
        self.phase("before", "new-slot")
        (self.saves / "new-slot.ess").write_bytes(b"ess")
        with self.assertRaisesRegex(save_guard.GuardError, "expected_missing=1"):
            self.phase("closed", "new-slot")
        (self.saves / "new-slot.skse").write_bytes(b"")
        with self.assertRaisesRegex(save_guard.GuardError, "empty file"):
            self.phase("closed", "new-slot")

    def test_slot_collision_is_rejected_before_launch(self):
        (self.saves / "new-slot.skse").write_bytes(b"old")
        with self.assertRaisesRegex(save_guard.GuardError, "already exists"):
            self.phase("before", "new-slot")
        self.assertFalse((self.trial / "saves-before.json").exists())

    def test_unstable_closed_samples(self):
        self.phase("before", "new-slot")
        self.write_pair()
        self.delay.side_effect = lambda _: (self.saves / "new-slot.skse").write_bytes(b"race")
        with self.assertRaisesRegex(save_guard.GuardError, "between closed samples"):
            self.phase("closed", "new-slot")

    def test_phase_order_and_modified_baseline(self):
        with self.assertRaisesRegex(save_guard.GuardError, "out of order"):
            self.phase("closed")
        self.phase("before")
        with self.assertRaisesRegex(save_guard.GuardError, "out of order"):
            self.phase("before")
        with self.assertRaisesRegex(save_guard.GuardError, "out of order"):
            self.phase("restored")
        self.phase("closed")
        baseline = self.trial / "saves-before.json"
        baseline.write_text(json.dumps(json.loads(baseline.read_text(encoding="utf-8"))),
                            encoding="utf-8")
        with self.assertRaisesRegex(save_guard.GuardError, "does not refer"):
            self.phase("restored")

    def test_cli_failure_produces_private_diagnostic(self):
        with redirect_stderr(io.StringIO()) as stderr:
            result = save_guard.main(["before", str(self.trial), str(self.saves), "../private"])
        self.assertEqual(result, 1)
        self.assertIn("failed", stderr.getvalue())
        self.assertNotIn("private", stderr.getvalue())
