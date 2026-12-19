"""Read-only animation pilot and PGLite cache path boundaries."""
from contextlib import ExitStack
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

from startup.suite.harness import hkx_probe as hkx
from startup.suite.harness.support.pg_cache import classification


class GeneratedCache(unittest.TestCase):
    def test_exact_virtual_name_under_mo2_provider_only(self):
        path = "SKSE/Plugins/PGLite/cache/classification.bin"
        for prefix in ("mods/Generated Cache/", "overwrite/"):
            self.assertTrue(classification(prefix + path.upper()))
        for other in ("", "mods/", "mods/../", "mods/A/B/", "mods/A:/", "logs/", "overwrite/other/"):
            self.assertFalse(classification(other + path))
        for suffix in (".old", "/backup", ".log"):
            self.assertFalse(classification("mods/Cache/" + path + suffix))


class HkxProbe(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory())).resolve()
        self.hkx = self.root / "sample.hkx"
        self.hkx.write_bytes(b"sample")
        self.mtime = self.hkx.stat().st_mtime_ns
        self.trial = Mock(root=self.root, d=self.root, mode="data", items=([("sample.hkx", 6, self.mtime)], {}))
        self.game = Mock(pid=42)
        self.game.is_running.return_value = True
        self.game.create_time.return_value = 0
        stack.enter_context(patch.object(hkx, "LOGS", self.root))
        stack.enter_context(patch.object(hkx, "memory", return_value=dict(available=8 * 1024**3)))

    @unittest.skipUnless(sys.platform == "win32", "Native reader")
    def test_shared_read_checks_file_and_preserves_contents(self):
        first = hkx.fetch(self.hkx, 6, self.mtime, contents=False)
        self.assertEqual(first, hkx.fetch(self.hkx, 6, self.mtime, contents=True))
        with self.assertRaisesRegex(ValueError, "input changed"):
            hkx.fetch(self.hkx, 6, self.mtime + 1, contents=True)
        with self.assertRaisesRegex(ValueError, "Changed"):
            hkx.fetch(self.hkx, 7, self.mtime, contents=False)
        self.assertEqual(self.hkx.read_bytes(), b"sample")
        self.assertEqual(self.hkx.stat().st_mtime_ns, self.mtime)

    def test_stops_on_directory_cache_before_read(self):
        (self.root / "OpenAnimationReplacer.log").write_text("Starting directory cache...")
        with patch.object(hkx, "fetch") as fetch:
            hkx.read_ahead(self.trial, self.game, threading.Event())
        fetch.assert_not_called()
        info = hkx.read(self.root / "hkx-study.json")
        self.assertEqual((info["exit"], info["completed"], info["bytes"]), ("cache", 0, 0))

    def test_rejects_outside_candidate(self):
        self.trial.items = ([("../sample.hkx", 6, self.mtime)], {})
        with patch.object(hkx, "fetch") as fetch, self.assertRaisesRegex(ValueError, "Unexpected HKX"):
            hkx.read_ahead(self.trial, self.game, threading.Event())
        fetch.assert_not_called()

    def test_open_mode_does_not_claim_data(self):
        self.trial.mode = "open"
        with patch.object(hkx, "fetch", return_value=(1, 2, 3)) as fetch:
            hkx.read_ahead(self.trial, self.game, threading.Event())
        fetch.assert_called_once_with(self.hkx, 6, self.mtime, contents=False)
        info = hkx.read(self.root / "hkx-study.json")
        self.assertEqual((info["exit"], info["completed"], info["bytes"]), ("complete", 1, 0))
