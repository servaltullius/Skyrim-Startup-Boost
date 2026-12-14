from pathlib import Path
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from startup.overlap.early import (EarlyInventory, Trees, eligible_shortcut, file_proof, roots_for,
                                  same_result, verified_output, stable_roots)
from startup.overlap.render import script
from startup.walkcache.mapper import inventory, ROOTS

HERE=Path(__file__).resolve().parents[1]
TOOL=HERE/'.local'/'Inventory63.exe'
SAMPLE=dict(stamp='a'*64,files=4,enabled=2,subfolders=2,workers=8,elapsed=0.7)


class EarlyTree(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        p=self.root/'profiles'/'selected'
        p.mkdir(parents=True)
        self.options=dict(instance=str(self.root),profile=str(p),game=str(self.root/'Game'),
                storage=str(self.root/'test'),binary=str(TOOL),sha256='0'*64)
        self.args=[str(self.root/'ModOrganizer.exe'),'-p',p.name,'moshortcut://:SKSE']
        self.paths=roots_for(self.options)
        for f in self.paths[1:]:(f/'textures'/'x').mkdir(parents=True)
        (self.paths[1]/'テスト'/'meshes').mkdir(parents=True)
        (self.paths[1]/'テスト'/'meshes'/'a.nif').write_bytes(b'a')
        (self.paths[2]/'textures'/'x'/'b.dds').write_bytes(b'test')
        (self.paths[0]).write_text('+テスト\n-other\n','utf-8')
        (self.root/'test').mkdir()

    def test_render(self):
        calls={}
        exec(script(self.options),calls)
        self.assertEqual(calls['SETTINGS'],self.options)
        self.assertTrue(eligible_shortcut(self.args,self.options))
        for args in [[],self.args[1:],self.args+['--more'],self.args[:2]+['p',self.args[-1]],
                     ['ModOrganizer.exe',*self.args[1:]],self.args[:-1]+['file:///app'],
                     self.args[:-1]+['moshortcut://:']]:
            self.assertFalse(eligible_shortcut(args,self.options))

    @unittest.skipUnless(os.name=='nt','uses Windows path semantics')
    def test_mo2_spelling_checked_both_times(self):
        alternate=self.paths[2].with_name('data')
        self.assertEqual(str(roots_for(self.options,alternate)[2]),str(alternate))
        self.assertEqual(str(stable_roots(self.options,alternate)[2]),str(stable_roots(self.options)[2]))
        self.assertEqual(str(stable_roots(self.options,alternate)[2]),str(self.paths[2].resolve()))
        with self.assertRaises(ValueError):roots_for(self.options,self.paths[1])
        with self.assertRaises(ValueError):stable_roots(self.options,self.paths[3])
        if TOOL.exists():
            self.options['sha256']=file_proof(TOOL).hex()
            real=inventory(self.options,self.paths)
            other=inventory(self.options,roots_for(self.options,alternate))
            self.assertNotEqual(real['stamp'],other['stamp'])
            self.assertEqual(real['files'],other['files'])

    def test_invalid(self):
        self.assertEqual(verified_output(json.dumps(SAMPLE)),SAMPLE)
        for key,value in [('stamp','a'*63),('enabled',0),('files',True),('workers',0),
                          ('subfolders',-1),('elapsed',float('nan')),('elapsed',8)]:
            with self.assertRaises(ValueError):
                verified_output(json.dumps({**SAMPLE,key:value}))
        self.assertFalse(same_result(SAMPLE,{**SAMPLE,'stamp':'0'*64}))

    def test_inactive(self):
        c=EarlyInventory()
        for marker in ('serial','disabled'):
            (self.root/'test'/marker).touch()
            c.start(self.args,self.options,ROOTS)
            self.assertEqual(c.evidence['state'],'serial')
            self.assertIsNone(c.child)
        self.assertIs(c.run(self.options,self.paths,ROOTS,lambda *args:SAMPLE),SAMPLE)
        c.close()
        c.close()

    def test_change_causes_full_read(self):
        c=EarlyInventory()
        c.child=object()
        with patch.object(c,'collect',return_value=None):
            self.assertIs(c.run(self.options,self.paths,ROOTS,lambda *args:SAMPLE),SAMPLE)

    def test_comparison_uses_fresh(self):
        c=EarlyInventory()
        c.child=object()
        c.audit=True
        with patch.object(c,'collect',return_value={**SAMPLE,'stamp':'f'*64}):
            self.assertIs(c.run(self.options,self.paths,ROOTS,lambda *args:SAMPLE),SAMPLE)
            self.assertFalse(c.evidence['matched'])

    @unittest.skipUnless(os.name=='nt','requires Windows')
    def test_ntfs_directory_rename_and_changes(self):
        for i,root in enumerate(self.paths[1:]):
            folder=root/'textures'/'x'
            f=folder/'a.txt'
            f.write_bytes(b'x')
            def change_size():f.write_bytes(b'longer')
            def rename():f.rename(folder/'b.txt')
            def child():(folder/'sub').mkdir()
            for change in [change_size,rename,child]:
                watch=Trees(self.paths[1:])
                try:
                    self.assertEqual(watch.changed(),[])
                    change()
                    self.assertEqual(watch.k.WaitForSingleObject(watch.handles[i],1500),0)
                    self.assertEqual(watch.changed(),[i])
                    self.assertEqual(watch.changed(),[i])
                finally:
                    watch.close()
                    self.assertFalse(watch.handles)

    @unittest.skipUnless(os.name=='nt' and TOOL.exists(),'requires the Windows inventory build')
    def test_native_result_and_fallback(self):
        self.options['sha256']=file_proof(TOOL).hex()
        # Newly created Temp trees may deliver late notifications. Treat a
        # signalled tree as a real fallback and check its fresh result too.
        baseline=inventory(self.options,self.paths)
        for mode in ('compared','used','changed','profile','paths','expired'):
            for attempt in range(4):
                c=EarlyInventory()
                self.addCleanup(c.close)
                c.start(self.args,self.options,ROOTS,audit=mode=='compared')
                self.assertIsNotNone(c.child,c.evidence)
                self.assertEqual(c.child.wait(5),0)
                if not c.guard.changed():break
                fresh=c.run(self.options,self.paths,ROOTS,inventory)
                self.assertEqual(c.evidence['state'],'changed')
                self.assertTrue(same_result(fresh,inventory(self.options,self.paths)))
            else:
                self.fail("the test never observed a stable tree")
            if mode=='changed':
                (self.paths[3]/'textures'/'x'/'new.dds').write_bytes(b'ab')
                self.assertEqual(c.guard.k.WaitForSingleObject(c.guard.handles[2],1500),0)
            if mode=='profile':
                with self.paths[0].open('ab') as f:f.write(b'-extra\n')
            if mode=='expired':
                c.started-=9
            paths=self.paths
            if mode=='paths':paths=(*self.paths[:2],self.paths[3],self.paths[2])
            calls=[]
            def serial(o,p):
                calls.append(1)
                return inventory(o,p)
            result=c.run(self.options,paths,ROOTS,serial)
            self.assertEqual(c.evidence['state'],mode,c.evidence)
            self.assertTrue(same_result(result,inventory(self.options,paths)))
            if mode in ('used','compared'):
                self.assertTrue(same_result(result,baseline))
            self.assertEqual(len(calls),int(mode!='used'))
            self.assertIsNone(c.child)
            self.assertIsNone(c.guard)

if __name__=='__main__':
    unittest.main()
