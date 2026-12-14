import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from startup.stacks import critical_sources as src


class SelectSource(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name).resolve()
        scope=patch.object(src,'LOCAL',self.root)
        scope.start()
        self.addCleanup(scope.stop)
        self.a,self.b=[self.root/k for k in ('a','b')]
        self.name='case.dll'
        for p in (self.a,self.b):
            p.mkdir()
            (p/self.name).write_bytes(p.name.encode())
            (p/'case.pdb').write_bytes(b'test')
        self.expected=src.checksum(self.b/self.name)

    def choose(self):
        return src.select_measured(self.name,self.expected,[self.a,self.b])

    def test_match_real_bytes(self):
        self.assertEqual(self.choose(),self.b/self.name)

    def test_ambiguity(self):
        (self.a/self.name).write_bytes(b'b')
        with self.assertRaisesRegex(Exception,'missing or ambiguous'):
            self.choose()

    def test_changed_image(self):
        (self.b/self.name).write_bytes(b'other')
        with self.assertRaisesRegex(Exception,'missing or ambiguous'):
            self.choose()

    def test_missing_symbols(self):
        (self.b/'case.pdb').rename(self.b/'unused.pdb')
        with self.assertRaisesRegex(Exception,'missing or ambiguous'):
            self.choose()

    def test_outside(self):
        with patch.object(src,'LOCAL',self.a):
            with self.assertRaisesRegex(Exception,'nonlocal image'):
                self.choose()
