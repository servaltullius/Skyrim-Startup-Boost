import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from startup.suite.harness import held_saves


class HeldSavesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def trial(self, tag, saves, restored=True, when=1_700_000_000):
        folder = self.root / tag / "held/profile/saves"
        folder.mkdir(parents=True)
        for name, text in saves.items():
            (folder / name).write_text(text)
            os.utime(folder / name, (when, when))
        if restored:
            (self.root / tag / "saves-restored.json").write_text("{}")
        return folder

    def test_only_the_same_save_is_shared(self):
        old = self.trial("T9", {"same.ess": "one", "text.ess": "two", "time.ess": "three", "gone.ess": "four"})
        new = self.trial("T10", {"same.ess": "one", "text.ess": "owt", "time.ess": "three", "new.ess": "five"})
        os.utime(new / "time.ess", (1, 1))
        stamp = (new / "same.ess").stat().st_mtime_ns
        self.assertEqual(held_saves.share(self.root / "T10"),
                         {"linked": 1, "linked_bytes": 3, "own": 3, "own_bytes": 12})
        self.assertTrue(os.path.samefile(old / "same.ess", new / "same.ess"))
        self.assertEqual((new / "same.ess").stat().st_mtime_ns, stamp)
        self.assertEqual({p.name: p.read_text() for p in new.iterdir()},
                         {"same.ess": "one", "text.ess": "owt", "time.ess": "three", "new.ess": "five"})
        self.assertEqual({p.name: p.read_text() for p in old.iterdir()},
                         {"same.ess": "one", "text.ess": "two", "time.ess": "three", "gone.ess": "four"})
        self.assertEqual([p.name for p in new.parent.iterdir()], ["saves"])

    def test_a_trial_that_stopped_early_does_not_break_the_chain(self):
        good = self.trial("T7", {"a.ess": "one"})
        self.trial("T8", {})
        unrestored = self.trial("T9", {"a.ess": "one"}, restored=False)
        later = self.trial("T11", {"a.ess": "one"})
        (self.root / "Test4").mkdir()
        new = self.trial("T10", {"a.ess": "one"})
        self.assertEqual(held_saves.share(self.root / "T10")["linked"], 1)
        self.assertTrue(os.path.samefile(good / "a.ess", new / "a.ess"))
        for other in (unrestored, later):
            self.assertEqual((other / "a.ess").stat().st_nlink, 1)

    def test_every_failure_leaves_the_copy(self):
        old = self.trial("T1", {"a.ess": "one"})
        new = self.trial("T2", {"a.ess": "one"})
        for name in ("link", "replace"):
            with self.subTest(name), mock.patch.object(held_saves.os, name, side_effect=OSError):
                self.assertEqual(held_saves.share(self.root / "T2")["own"], 1)
        spare = self.root / "links"
        spare.mkdir()
        for n in range(1023):
            os.link(old / "a.ess", spare / str(n))
        self.assertEqual(held_saves.share(self.root / "T2")["own"], 1)
        self.assertEqual((new / "a.ess").stat().st_nlink, 1)
        self.assertEqual((new / "a.ess").read_text(), "one")
        self.assertEqual([p.name for p in new.parent.iterdir()], ["saves"])

    def test_first_trial_keeps_its_copies(self):
        self.trial("T1", {"a.ess": "one"})
        self.assertEqual(held_saves.share(self.root / "T1"), {"linked": 0, "linked_bytes": 0, "own": 1, "own_bytes": 3})


if __name__ == "__main__":
    unittest.main()
