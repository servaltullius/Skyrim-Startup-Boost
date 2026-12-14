import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from startup.kit.manage import VFS,Kit,digest,sha,settings,photo_line,add_filter,exists


class LocalKit(unittest.TestCase):
    def put(self,p,b):
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(b)
        return digest(b)

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()/'작은 모드팩'
        self.files=self.root.parent/'받은 파일'
        game=self.root/'Stock Game'
        pin=dict(schema=1,mo2=self.put(self.root/'ModOrganizer.exe',b'mo'),
                 runtime=self.put(game/'SkyrimSE.exe',b'game'),
                 dependencies={},blocked=['Old.audit'],payload={},required={},prior={},loader={})
        self.p=self.root/'overwrite/SKSE/Plugins'
        self.p.mkdir(parents=True)
        self.put(self.p/'other.ini',b'unrelated')
        self.put(self.root/'profiles/시험/modlist.txt','+새 모드\r\n+구버전\r\n-비활성\r\n'.encode())
        dirs=[self.root/'mods'/name/'SKSE/Plugins' for name in ['새 모드','구버전','비활성']]
        pin['dependencies']['target.dll']=self.put(dirs[0]/'target.dll',b'new')
        self.put(dirs[1]/'target.dll',b'old')
        self.put(dirs[2]/'Old.audit',b'test')
        pin['required']['test.bin']=self.put(dirs[0]/'test.bin',b'bin')
        pin['loader']['loader.exe']=self.put(dirs[1].parents[1]/'Root/loader.exe',b'rt')
        self.config=self.root/'ModOrganizer.ini'
        path=str(game).replace('\\','\\\\')
        self.ini=('gameName=Skyrim Special Edition\r\nselected_profile=@ByteArray(시험)\r\ngamePath=@ByteArray('+path+
                  ')\r\nRootBuilder\\exclusions="Data,Other"\r\ncounter=7\r\n').encode()
        self.put(self.config,self.ini)
        for name in VFS:
            pin['prior'][name]=self.put(self.root/name,b'base-'+name.encode())
        for name,layer in [(v,'vfs') for v in VFS]+[('target.dll','tested'),('test.fast','tested'),('core.dll','core'),('wait.dll','wait')]:
            h=self.put(self.files/'payload'/name,b'kit-'+name.encode())
            pin['payload'][name]=dict(sha=h,layer=layer)
        self.key=self.put(self.files/'manifest.json',json.dumps(pin).encode())
        self.kit=Kit(self.root,self.files,self.key)
        self.old={k:(sha(self.root/k),(self.root/k).stat().st_mtime_ns) for k in VFS}

    def original(self):
        for k,(h,t) in self.old.items():
            self.assertEqual((sha(self.root/k),(self.root/k).stat().st_mtime_ns),(h,t))
        self.assertEqual((self.p/'other.ini').read_bytes(),b'unrelated')
        self.assertEqual([p.name for p in self.p.iterdir()],['other.ini'])
        self.assertFalse(exists(self.kit.live))

    def test_dry_check_and_modes(self):
        self.assertEqual(settings(self.root)[0],'시험')
        for m,w,n in [('vfs',False,4),('core',False,5),('tested',False,7),('tested',True,8)]:
            self.assertEqual(len(self.kit.check(m,w)['files']),n)
            self.kit.enable(m,w,False)
            self.assertEqual(len(self.kit.verify()['files']),n)
            with self.assertRaises(ValueError):self.kit.enable(m,w,False)
            self.kit.restore()
            self.original()

    @unittest.skipUnless(os.name=='nt','Windows metadata and ReplaceFileW')
    def test_ini_delta_and_stream(self):
        stream=Path(str(self.root/VFS[0])+':Zone.Identifier')
        stream.write_bytes(b'[ZoneTransfer]\r\nZoneId=3\r\n')
        # Creating an ADS updates the file's last-write timestamp itself.
        self.old[VFS[0]]=(sha(self.root/VFS[0]),(self.root/VFS[0]).stat().st_mtime_ns)
        self.kit.enable('tested',False,True)
        self.assertEqual(photo_line(self.config.read_bytes()),add_filter(photo_line(self.ini)))
        self.config.write_bytes(self.config.read_bytes().replace(b'counter=7',b'counter=8'))
        self.kit.restore()
        self.original()
        self.assertEqual(stream.read_bytes(),b'[ZoneTransfer]\r\nZoneId=3\r\n')
        self.assertEqual(self.config.read_bytes(),self.ini.replace(b'counter=7',b'counter=8'))

    def test_no_overwrite(self):
        p=self.p/'test.fast'
        self.put(p,b'user')
        with self.assertRaises(ValueError):self.kit.check('tested',False)
        self.assertEqual(p.read_bytes(),b'user')
        self.assertFalse(exists(self.kit.vault))

    def test_validation_before_restore(self):
        self.kit.enable('tested',False,False)
        p=self.p/'core.dll'
        b=p.read_bytes()
        p.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.kit.restore()
        self.assertEqual((self.root/VFS[1]).read_bytes(),b'kit-'+VFS[1].encode())
        self.assertEqual(p.read_bytes(),b'changed')
        p.write_bytes(b)
        self.kit.restore()
        self.original()

    def test_interrupted_copy(self):
        old=Path.rename
        def injected(source,to):
            if source.parent.name=='new' and source.name==VFS[2]:
                raise OSError('test failure')
            return old(source,to)
        with patch.object(Path,'rename',injected),self.assertRaises(OSError):
            self.kit.enable('tested',True,False)
        self.original()

    def test_untrusted_payload_and_provider(self):
        with self.assertRaises(ValueError):Kit(self.root,self.files,'0'*64)
        self.put(self.root/'mods/새 모드/SKSE/Plugins/target.dll',b'user version')
        with self.assertRaises(ValueError):self.kit.check('tested',False)
        self.put(self.files/'payload/core.dll',b'not the kit')
        with self.assertRaises(ValueError):self.kit.check('core',False)
        self.original()

    def test_hardlink(self):
        os.link(self.root/VFS[0],self.root/'shared.dll')
        with self.assertRaises(ValueError):self.kit.check('vfs',False)
        self.original()

    def test_escape(self):
        self.put(self.root/'profiles/시험/modlist.txt',b'+..\\outside\n')
        with self.assertRaises(ValueError):self.kit.check('tested',False)
        self.original()
