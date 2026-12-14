import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from startup.shareddirs import candidate
from startup.walkcache import mapper
from startup.shareddirs import render

ROOT=Path(__file__).resolve().parents[1]
BUILDS=ROOT/'.local'


class SharedDirs(unittest.TestCase):
    def setUp(self):
        ctx=tempfile.TemporaryDirectory()
        self.addCleanup(ctx.cleanup)
        self.temp=Path(ctx.name)
        self.options={'storage':str(self.temp),'audit':False}
        self.ref=dict(files=500,enabled=21,subfolders=160,stamp='a'*64)
        self.trying=dict(self.ref,reused=17)
        for name,value in dict(regular=mapper.regular,exclusive=mapper.exclusive,inventory=lambda *_:self.ref,need=mapper.need).items():
            p=patch.object(candidate,name,value,create=True)
            p.start()
            self.addCleanup(p.stop)

    def adapt(self,mode,code=0):
        if mode:(self.temp/'selection').write_bytes(mode)
        with patch.object(candidate,'present_inventory',return_value=(code,self.trying if not code else None)) as call:
            obj=candidate.dir_inventory(self.options,())
            self.assertEqual(call.called,mode in (b'check',b'use'))
            return obj

    def test_missing(self):self.assertIs(self.adapt(None),self.ref)
    def test_bad_mode(self):self.assertIs(self.adapt(b'USE'),self.ref)
    def test_physical(self):self.assertIs(self.adapt(b'reference'),self.ref)
    def test_candidate(self):self.assertIs(self.adapt(b'use'),self.trying)
    def test_invalid(self):
        for code in range(1,9):
            self.assertIs(self.adapt(b'use',code),self.ref)

    def test_disagreement(self):
        self.options['audit']=True
        self.trying['stamp']='b'*64
        self.assertIs(self.adapt(b'check'),self.ref)
        d=json.loads(next(self.temp.glob('reuse-*.json')).read_text())
        self.assertFalse(d['used'])
        self.assertFalse(d['match'])

    def test_probe_failure(self):
        (self.temp/'selection').write_bytes(b'use')
        with patch.object(candidate,'present_inventory',side_effect=OSError('failed')):
            self.assertIs(candidate.dir_inventory(self.options,()),self.ref)

    def test_binding(self):
        src=render.script(dict(self.options,sha256=render.REFERENCE,audit=True),'c'*64).decode()
        self.assertIn('def recheck(result,options,runner=inventory):',src)
        self.assertIn('def fingerprint(org,options,runner=dir_inventory):',src)
        self.assertEqual(src.count('def dir_inventory('),1)


@unittest.skipUnless(all((BUILDS/i).is_file() for i in
                         ('Inventory63.exe','SharedDirs-104b.exe','DirWatch-104b.exe','WatchLifecycle-104b.exe')),
                     'build the private Windows tests first')
class SharedPhysical(unittest.TestCase):
    def setUp(self):
        ctx=tempfile.TemporaryDirectory(dir=BUILDS)
        self.addCleanup(ctx.cleanup)
        self.temp=Path(ctx.name)
        self.mods=self.temp/'mods'
        self.models=[self.mods/'한글 이름 🐛',self.mods/'mid']
        for parent in [*self.models,self.temp/'data',self.temp/'overwrite']:
            for folder in ['메인','Root/DATA/Meshes/sub']:
                sub=parent/('textures/'+folder if folder=='메인' else folder)
                sub.mkdir(parents=True)
                (sub/'sample 한글.bin').write_bytes(b'abc')
        listing=self.temp/'modlist.txt'
        listing.write_bytes(('#test\r\n-a\r\n+empty_separator\r\n+'+self.models[0].name+
                             '\r\n+mid\r\n').encode('utf-8-sig'))
        self.args=[listing,self.mods,self.temp/'data',self.temp/'overwrite',*mapper.ROOTS]
        self.file=self.models[0]/'textures'/'메인'/'sample 한글.bin'

    def compare(self):
        def run(name):
            return subprocess.check_output([BUILDS/name,*self.args],timeout=8,text=True)
        reference=json.loads(run('Inventory63.exe'))
        self.assertEqual(run('SharedDirs-104b.exe').split(),[str(reference[k]) for k in
                                                            ('stamp','files','subfolders','enabled')])
        return reference['stamp']

    def test_exact(self):
        before=self.compare()
        self.file.write_bytes(b'changed')
        after=self.compare()
        self.assertNotEqual(before,after)
        self.file.with_name('ignore.me').write_bytes(b'3')
        self.assertNotEqual(after,self.compare())

    @unittest.skipUnless((BUILDS/'DirExport-104.dll').is_file(),'compile the export ABI fixture first')
    def test_preloaded_export(self):
        import ctypes
        import sys
        # Exercise the real WinDLL constructor in a fresh interpreter. Only the
        # inert fixture is loaded. Production code must use the existing handle.
        dll=self.temp/'usvfs_x64.dll'
        dll.write_bytes((BUILDS/'DirExport-104.dll').read_bytes())
        source="""import ctypes as c,sys
from pathlib import Path
from startup.walkcache.mapper import regular,checksum,need,ROOTS
from startup.shareddirs import candidate as mod
for name in ('regular','checksum','need','ROOTS'):setattr(mod,name,globals()[name])
p=Path(sys.argv[1])
inputs=dict(binary=str(p),sha256=checksum(p),instance=str(p.parent),snapshot_dll=checksum(p))
args=['목록','mods','data','overwrite']
try:mod.present_inventory(inputs,args)
except ValueError as e:assert str(e)=='no module'
else:raise RuntimeError('module loaded too early')
fixture=c.WinDLL(str(p))
code,inventory=mod.present_inventory(inputs,args)
assert code==0 and inventory['stamp']=='07'+'00'*31
assert inventory['files']==4500 and inventory['subfolders']==175
assert inventory['enabled']==125 and inventory['reused']==123
"""
        subprocess.run([sys.executable,'-B','-X','utf8','-c',source,dll],cwd=ROOT,check=True,timeout=8)

    def test_lifetime(self):
        result=subprocess.check_output([BUILDS/'WatchLifecycle-104b.exe',self.mods],text=True,timeout=5)
        self.assertIn('retained=1',result)

    def test_notifications(self):
        for action in [lambda:self.file.write_bytes(b'longer'),
                       lambda:self.file.with_name('new').mkdir(),
                       lambda:self.file.rename(self.file.with_name('다른 이름.bin'))]:
            with subprocess.Popen([BUILDS/'DirWatch-104b.exe',self.mods],stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,text=True) as proc:
                self.assertEqual(proc.stdout.readline().strip(),'ready')
                action()
                proc.communicate('1\n',timeout=5)
                self.assertEqual(proc.returncode,0)


if __name__=='__main__':unittest.main()
