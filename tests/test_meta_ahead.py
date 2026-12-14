import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from PyQt6.QtCore import QSettings, QCoreApplication
    from startup.meta import ReadAhead as meta
except ImportError:
    meta = None


@unittest.skipIf(meta is None, 'optional Qt probe')
class Metadata(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def test_loader_does_not_persist_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('가 모드','B','No meta','Empty','Oversize'):
                (root/name).mkdir()
            path=root/'가 모드/meta.ini'
            path.write_bytes(b'[General]\r\nversion=abc\r\n')
            second=root/'B/meta.ini'
            second.write_bytes(b'[General]\r\nversion=def\r\n')
            (root/'Empty/meta.ini').write_bytes(b'')
            (root/'Oversize/meta.ini').write_bytes(b'a'*1048577)
            before={f:(f.stat().st_mtime_ns,f.read_bytes()) for f in root.rglob('meta.ini')}
            w=meta.ReadAhead(d,2).begin()
            try:
                self.assertTrue(all(event.wait(5) for event in w.full))
                self.assertEqual(QSettings(str(path),meta.FORMAT).value('version'),'abc')
                self.assertEqual({f:(f.stat().st_mtime_ns,f.read_bytes()) for f in root.rglob('meta.ini')},before)
                # The live application must still see new file lengths and modification times.
                mtime=path.stat().st_mtime_ns+8_000_000_000
                path.write_bytes(b'[General]\r\nversion=xyz\r\n')
                os.utime(path,ns=(mtime,mtime))
                self.assertEqual(QSettings(str(path),meta.FORMAT).value('version'),'xyz')
                second.write_bytes(b'[General]\r\nversion=larger\r\n')
                self.assertEqual(QSettings(str(second),meta.FORMAT).value('version'),'larger')
                self.assertFalse((root/'No meta/meta.ini').exists())
            finally:
                result=w.finish()
            self.assertEqual(sum(r['lookups'] for r in result),2)
            self.assertEqual(sum(r['skipped'] for r in result),3)
            self.assertFalse(any(r['errors'] or r['expired'] for r in result))
            self.assertFalse(any(t.is_alive() for t in w.workers))
            with self.assertRaises(RuntimeError):w.begin()

    def test_early_exit_and_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):meta.ReadAhead(d,0)
            with self.assertRaises(ValueError):meta.ReadAhead(d,6)
            a=meta.ReadAhead(d,1,.025).begin()
            a.workers[0].join(1)
            self.assertTrue(a.finish()[0]['expired'])
            b=meta.ReadAhead(d,1)
            b.finish()
            with self.assertRaises(RuntimeError):b.begin()
            with patch.object(meta,'folders',side_effect=PermissionError):
                c=meta.ReadAhead(d,1).begin()
                self.assertTrue(c.full[0].wait(2))
                self.assertEqual(c.finish()[0]['errors'],1)
