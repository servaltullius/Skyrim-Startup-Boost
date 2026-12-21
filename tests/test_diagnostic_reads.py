import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from startup.suite.harness import diagnostics as diag


@unittest.skipUnless(os.name == "nt", "Windows direct I/O")
class DiagnosticReadTest(unittest.TestCase):
    def test_unaligned_eof_and_backup_match_buffered_manifest(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, old, new = (root / name for name in ("logs", "plain", "direct"))
            for d in (source, old, new):
                d.mkdir()
            size = diag.DIRECT_BLOCK
            for n in (0, size - 1, size, size + 1, 2 * size + 4095):
                data = bytes(range(256)) * (n // 256) + bytes(range(n % 256))
                p = source / str(n)
                p.write_bytes(data)
                self.assertEqual(diag.direct_digest(p, n), hashlib.sha256(data).hexdigest())
            # Direct mode must also verify a newly written copy, including its partial final block.
            for target in (new, old):
                diag.mirror("before", target, root / "archive", {"skse": source}, direct=target == new)
            repeat = root / "repeat"
            repeat.mkdir()
            diag.mirror("before", repeat, root / "archive", {"skse": source}, direct=True)
            self.assertEqual(json.loads((old / "diagnostic-backup.json").read_bytes()),
                             json.loads((new / "diagnostic-backup.json").read_bytes()))
            self.assertEqual((repeat / "diagnostic-backup.json").read_bytes(),
                             (new / "diagnostic-backup.json").read_bytes())

    def test_short_read_and_bad_backup_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, archive = root / "source", root / "archive"
            source.mkdir()
            archive.mkdir()
            p = source / "dump"
            size = diag.DIRECT_BLOCK
            p.write_bytes(b"a" * size)
            with self.assertRaises(ValueError):
                diag.direct_digest(p, size + 1)
            with patch("win32file.ReadFile", return_value=(0, b"short")), self.assertRaises(ValueError):
                diag.direct_digest(p, size)
            (archive / diag.digest(p)).write_bytes(b"b" * size)
            with self.assertRaisesRegex(ValueError, "Backup changed"):
                diag.mirror("before", root, archive, {"skse": source}, direct=True)
            self.assertFalse((root / "diagnostic-backup.json").exists())
