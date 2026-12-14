"""Test the exact standalone installer against a private MO2-shaped directory."""
import os
import sys
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from startup.walkcache.build_addon import build_data,archive,script_settings,sha,digest,FILE,HELPER
from startup.walkcache.render_mapper import script


@unittest.skipUnless(sys.platform=='win32','requires Windows no-replace move')
class Addon(unittest.TestCase):
    builder=staticmethod(build_data)
    class_name='CatalogInstall'
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work=Path(tmp.name).resolve()
        if not work.as_posix().isascii():self.skipTest('ASCII CRDW location')
        self.root=r=work/'MO'
        package=work/'addon'
        self.profile=profile='프로필 이름'
        game=r/'Stock Game'
        self.log=work/'CRDW.log'
        mod=r/'mods'/'모드 예시'/'SKSE'/'Plugins'
        self.p=r/'profiles'/profile
        self.mods=r/'plugins'
        self.pycache=self.mods/'__pycache__'
        self.live=self.mods/FILE
        for d in (game/'Data',mod,r/'overwrite',self.p,self.pycache,package):
            d.mkdir(parents=True)
        (r/'ModOrganizer.ini').write_text('selected_profile='+profile+'\ngameName=Skyrim Special Edition\n'
                                          'gamePath='+str(game)+'\n','utf8')
        (self.p/'modlist.txt').write_text('+모드 예시\n-비활성\n','utf-8')
        self.cfg=mod/'CRDW.ini'
        self.cfg.write_bytes(b'ShowPopUp=b:false\nMode=s:ACCELERATE\nCacheDirectory=s:Data/SKSE/Plugins/\n')
        self.keep=r/'overwrite'/'user.cache'
        self.keep.write_bytes(b'original')
        probed={self.cfg.name:sha(self.cfg)}
        for p in (r/'ModOrganizer.exe',r/'usvfs_x64.dll',game/'SkyrimSE.exe',mod/'CRDW.dll'):
            p.write_bytes(p.name.encode())
            probed[p.name]=sha(p)
        self.expected=(self.cfg.read_bytes(),self.keep.read_bytes(),(r/'ModOrganizer.ini').read_bytes())
        files=self.builder(probed,b'harmless placeholder')
        self.assertEqual(archive(files),archive(self.builder(probed,b'harmless placeholder')))
        for k,data in files.items():(package/k).write_bytes(data)
        self.package=package
        env={'__name__':'addon','__file__':str(package/'catalog.py')}
        exec(compile(files['catalog.py'],'catalog.py','exec'),env)
        self.installer=env[self.class_name](r,package,digest(files['catalog.json']))

    def tearDown(self):
        if hasattr(self,'expected'):
            self.assertEqual(self.expected,(self.cfg.read_bytes(),self.keep.read_bytes(),
                                           (self.root/'ModOrganizer.ini').read_bytes()))

    def test_real_template_and_rollback(self):
        i=self.installer
        i.prepare(self.profile,self.log)
        self.assertFalse(i.vault.exists())
        r=i.enable(self.profile,self.log)
        self.assertEqual(i.verify(),r)
        opt=script_settings(self.live.read_bytes())
        self.assertEqual(self.live.read_bytes(),script(opt))
        self.assertEqual(Path(opt['profile']),self.p)
        self.assertTrue(Path(opt['storage']).is_dir())
        self.assertEqual(Path(opt['binary']).read_bytes(),b'harmless placeholder')
        with self.assertRaises(ValueError):i.enable(self.profile,self.log)
        pyc=self.pycache/'StartupCatalog.cpython-312.opt-2.pyc'
        info=self.live.stat()
        pyc.write_bytes(b'ABCD'+bytes(4)+(info.st_mtime_ns//10**9).to_bytes(4,'little')+
                        info.st_size.to_bytes(4,'little')+b'test')
        self.assertEqual(r,i.restore())
        self.assertFalse(pyc.exists() or self.live.exists() or i.receipt.exists())
        self.assertTrue((i.vault/r['id']/pyc.name).is_file())
        self.assertTrue((i.vault/r['id']/'recovered.py').is_file())
        new=i.enable(self.profile,self.log)
        self.assertNotEqual(new['id'],r['id'])
        i.restore()

    def test_preexisting_plugin(self):
        self.live.write_bytes(b'existing')
        with self.assertRaises(ValueError):self.installer.enable(self.profile,self.log)
        self.assertEqual(self.live.read_bytes(),b'existing')

    def test_stop_on_foreign_bytecode(self):
        i=self.installer
        i.enable(self.profile,self.log)
        pyc=self.pycache/'StartupCatalog.cpython-312.pyc'
        pyc.write_bytes(b'foreign contents here')
        with self.assertRaises(ValueError):i.restore()
        self.assertTrue(pyc.exists() and i.receipt.exists() and self.live.exists())

    def test_mutated_plugin_blocks_recovery(self):
        i=self.installer
        i.enable(self.profile,self.log)
        self.live.write_bytes(b'user-edited')
        with self.assertRaises(ValueError):i.restore()
        self.assertEqual(self.live.read_bytes(),b'user-edited')

    def test_wrong_provider(self):
        (self.p/'modlist.txt').write_text('-모드 예시\n',encoding='utf8')
        with self.assertRaises(ValueError):self.installer.enable(self.profile,self.log)
        self.assertFalse(self.live.exists())

    def test_unverified_payload(self):
        (self.package/HELPER).write_bytes(b'changed')
        with self.assertRaises(ValueError):self.installer.enable(self.profile,self.log)
        self.assertFalse(self.live.exists())

    def test_interrupted_before_plugin(self):
        i=self.installer
        i.enable(self.profile,self.log)
        self.live.rename(self.root/'uncommitted.py')
        i.restore()
        self.assertTrue((self.root/'uncommitted.py').is_file())
        self.assertFalse(i.receipt.exists())


from startup.meta.build_paired import paired_data
from startup.meta.render import render
from startup.meta.paired import METADATA, METASRC


class Paired(Addon):
    builder=staticmethod(paired_data)
    class_name='PairedInstall'

    def test_live_bytes(self):
        i=self.installer
        rec=i.enable(self.profile,self.log)
        original=render(self.root,i.vault/rec['id']/'metadata',4)
        self.assertEqual(i.reader.read_bytes(),original)
        i.restore()
        self.assertFalse(i.reader.exists())
        self.assertEqual((i.vault/rec['id']/'reader-recovered.py').read_bytes(),original)

    def test_preexisting_reader(self):
        i=self.installer
        i.reader.write_bytes(b'existing file')
        with self.assertRaises(ValueError):i.enable(self.profile,self.log)
        self.assertFalse(self.live.exists() or i.receipt.exists())
        self.assertEqual(i.reader.read_bytes(),b'existing file')

    def test_mutated_reader_blocks_both(self):
        i=self.installer
        i.enable(self.profile,self.log)
        i.reader.write_bytes(b'edited')
        with self.assertRaises(ValueError):i.restore()
        self.assertTrue(self.live.is_file() and i.receipt.is_file())
        self.assertEqual(i.reader.read_bytes(),b'edited')

    def test_reader_template_change(self):
        (self.package/METASRC).write_bytes(b'edited')
        with self.assertRaises(ValueError):self.installer.enable(self.profile,self.log)
        self.assertFalse(self.live.exists() or self.installer.reader.exists())

    def test_interrupted_before_plugin(self):
        i=self.installer
        rec=i.enable(self.profile,self.log)
        folder=i.vault/rec['id']
        i.reader.rename(folder/METADATA)
        i.reader.write_bytes(b'foreign')
        self.assertEqual(i.restore(),rec)
        self.assertFalse(self.live.exists() or i.receipt.exists())
        self.assertEqual(i.reader.read_bytes(),b'foreign')

    def test_bytecode_is_saved_for_both(self):
        i=self.installer
        rec=i.enable(self.profile,self.log)
        names=[]
        for src in (i.reader,self.live):
            bytecode=src.stem+'.cpython-312.opt-2.pyc'
            st=src.stat()
            body=b'ABCD'+bytes(4)+(st.st_mtime_ns//10**9).to_bytes(4,'little')+st.st_size.to_bytes(4,'little')
            (self.pycache/bytecode).write_bytes(body)
            names.append(bytecode)
        self.assertEqual(i.restore(),rec)
        for name in names:
            self.assertFalse((self.pycache/name).exists())
            self.assertTrue((i.vault/rec['id']/name).is_file())
