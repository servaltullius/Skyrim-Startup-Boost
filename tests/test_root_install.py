import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from startup.moactivity import install
from startup.moactivity.package import manager


class RootInstall(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        self.target=self.root.joinpath(*install.TREE)
        self.target.parent.mkdir(parents=True)
        self.source=b'from typing import List\r\nclass Example:\r\n    def enabledRootModFolders(self) -> List[str]:\r\n        return ["old"]\r\n'
        self.target.write_bytes(self.source)
        self.exe=self.root/'ModOrganizer.exe'
        self.exe.write_bytes(b'fake application for tests')
        self.vault=self.root/install.BACKUP
        self.backup=self.vault/'rootbuilder_paths.py.original'
        for symbol,p in [('EXE',self.exe),('ORIGINAL',self.target)]:
            pl=patch.object(install,symbol,install.sha(p))
            pl.start()
            self.addCleanup(pl.stop)

    def test_readonly_repeat_and_restore(self):
        original=self.target.stat().st_mtime_ns
        install.apply(self.root,'check')
        self.assertFalse(self.vault.exists())
        for mode in ('enable','enable','verify'):install.apply(self.root,mode)
        self.assertEqual(self.backup.read_bytes(),self.source)
        namespace={}
        exec(self.target.read_bytes(),namespace)
        self.assertEqual(namespace['Example']().enabledRootModFolders(),['old'])
        self.exe.write_bytes(b'upgraded')
        for mode in ('restore','restore'):install.apply(self.root,mode)
        self.assertEqual(self.target.read_bytes(),self.source)
        self.assertEqual(self.target.stat().st_mtime_ns,original)

    def test_changed_source_and_changed_backup(self):
        install.apply(self.root,'enable')
        installed=self.target.read_bytes()
        self.target.write_bytes(b'user revision')
        for mode in ('check','enable','verify','restore'):
            with self.assertRaises(ValueError):install.apply(self.root,mode)
        self.assertEqual(self.target.read_bytes(),b'user revision')
        self.target.write_bytes(installed)
        self.backup.write_bytes(b'unrelated version')
        with self.assertRaises(ValueError):install.apply(self.root,'restore')
        self.assertEqual(self.target.read_bytes(),installed)

    def test_new_executable_and_link(self):
        old=self.exe.read_bytes()
        self.exe.write_bytes(b'other')
        with self.assertRaises(ValueError):install.apply(self.root,'enable')
        self.exe.write_bytes(old)
        os.link(self.target,self.root/'other.py')
        with self.assertRaises(ValueError):install.apply(self.root,'check')
        self.assertFalse(self.vault.exists())

    def test_bundled_manager_is_self_contained(self):
        src=manager()
        self.assertNotIn(b'from startup.',src)
        scope={'__name__':'rootfolders_local_test','__file__':'rootfolders.py'}
        exec(src,scope)
        scope['ORIGINAL']=install.ORIGINAL
        self.assertEqual(scope['transform'](self.source),install.transform(self.source))
