import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from startup.suite.harness import pair, save_guard


class ArchivedPairTests(unittest.TestCase):
    slot = "SPS_Settings_B25"

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.trial = root / "opt2p1B25"
        self.run = self.trial / "B1"
        self.run.mkdir(parents=True)
        self.saves = root / "saves"
        self.saves.mkdir()
        (self.saves / "baseline.ess").write_bytes(b"unchanged")
        self.files = {self.slot + ".ess": b"save", self.slot + ".skse": b"side"}
        self.prepare()

    def write(self, name, data):
        (self.trial / name).write_text(json.dumps(data), encoding="utf-8")

    def prepare(self):
        for name in ("before", "closed", "restored"):
            (self.trial / f"saves-{name}.json").unlink(missing_ok=True)
        save_guard.advance("before", self.trial, self.saves, self.slot)
        for name, contents in self.files.items():
            (self.saves / name).write_bytes(contents)
            (self.run / name).write_bytes(contents)
        with patch.object(save_guard.time, "sleep"):
            save_guard.advance("closed", self.trial, self.saves, self.slot)
        for name in self.files:
            (self.saves / name).unlink()
        save_guard.advance("restored", self.trial, self.saves)
        self.write("session-after.json", dict(locked=False, running=[]))
        self.write("final.json", dict(aborted=False, deployment_absent=True, snapshot_unchanged=True,
                                      ini=dict(exact=True), new_crashes=[], save_drift=[]))
        self.write("B1/complete.json", dict(tag="B1", ready=True, timeout=False,
                                             crashes=0, stock_restored=True))
        self.write("B1/shutdown.json", dict(
            tag="B1", failed=False, rootbuilder_clear=True, processes=0,
            new_crashes=[], unexpected_save_changes=[], saves_archived={
                name: dict(exists=True, bytes=len(content),
                           sha256=hashlib.sha256(content).hexdigest().upper())
                for name, content in self.files.items()
            },
        ))

    def test_accepts_exact_pair(self):
        self.assertEqual(pair.verify(self.trial, self.slot).keys(), self.files.keys())

    def test_rejects_same_size_swapped_files(self):
        first, second = self.files
        (self.run / first).write_bytes(self.files[second])
        (self.run / second).write_bytes(self.files[first])
        with self.assertRaisesRegex(pair.PairError, "archived digest mismatch"):
            pair.verify(self.trial, self.slot)

    def test_rejects_swapped_shutdown_records_and_files(self):
        first, second = self.files
        (self.run / first).write_bytes(self.files[second])
        (self.run / second).write_bytes(self.files[first])
        shutdown = self.run / "shutdown.json"
        state = json.loads(shutdown.read_bytes())
        records = state["saves_archived"]
        records[first], records[second] = records[second], records[first]
        self.write("B1/shutdown.json", state)
        with self.assertRaisesRegex(pair.PairError, "save-guard filename"):
            pair.verify(self.trial, self.slot)

    def test_rejects_identical_contents_with_matching_records(self):
        self.files[self.slot + ".skse"] = self.files[self.slot + ".ess"]
        self.prepare()
        with self.assertRaisesRegex(pair.PairError, "identical contents"):
            pair.verify(self.trial, self.slot)

    def test_rejects_wrong_slot_and_partial_archive(self):
        with self.assertRaisesRegex(pair.PairError, "slot does not match"):
            pair.verify(self.trial, "SPS_Settings_B26")
        (self.run / (self.slot + ".skse")).unlink()
        with self.assertRaisesRegex(pair.PairError, "filenames differ"):
            pair.verify(self.trial, self.slot)

    def test_rejects_changed_evidence_chain(self):
        closed = self.trial / "saves-closed.json"
        closed.write_bytes(closed.read_bytes() + b" ")
        with self.assertRaisesRegex(pair.PairError, "record chain mismatch"):
            pair.verify(self.trial, self.slot)

    def test_rejects_active_or_unrestored_session(self):
        self.write("session-after.json", dict(locked=False, running=["SkyrimSE"]))
        with self.assertRaisesRegex(pair.PairError, "still active"):
            pair.verify(self.trial, self.slot)

    def test_cli_exit_status(self):
        self.assertEqual(pair.main([str(self.trial), self.slot]), 0)
        (self.trial / "final.json").unlink()
        self.assertEqual(pair.main([str(self.trial), self.slot]), 1)
