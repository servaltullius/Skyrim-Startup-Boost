"""Check the exact native executable used to gate the live walk trial."""
import json
import os
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

EXE=Path(__file__).resolve().parents[1]/'.local/Inventory61.exe'
MAPPER=EXE.with_name('Inventory63.exe')


@unittest.skipUnless(os.name=='nt' and EXE.is_file(),'build Windows inventory to run this test')
class Inventory(unittest.TestCase):
    @unittest.skipUnless(MAPPER.is_file(),'build MO2 inventory to run this test')
    def test_mapper_attributes(self):
        import stat
        with TemporaryDirectory() as d:
            home=Path(d)
            game,ow,mods=home/'game',home/'overwrite',home/'mods'
            res=mods/'a'/'Meshes'
            for path in game,ow,res:path.mkdir(parents=True)
            entries=home/'mods.txt'
            entries.write_text('+a',encoding='utf-8')
            mesh=res/'mesh'
            mesh.write_bytes(b'x')
            def stamp():
                return json.loads(run([MAPPER,entries,mods,game,ow,'meshes'],capture_output=True,
                                      check=True,timeout=10).stdout)['stamp']
            old=stamp()
            try:
                mesh.chmod(stat.S_IREAD)
                self.assertNotEqual(stamp(),old)
            finally:
                mesh.chmod(stat.S_IWRITE|stat.S_IREAD)
            self.assertEqual(stamp(),old)

    def test_inventory(self):
        with TemporaryDirectory() as d:
            home=Path(d)
            mods=home/'모드'
            game=home/'Game'/'Data'
            overwrite=home/'overwrite'
            tree=mods/'탐색'/'meshes'
            overlay=mods/'other'/'Root'/'Data'/'Meshes'
            for p in (tree,overlay,game,overwrite):
                p.mkdir(parents=True)
            listing=home/'modlist.txt'
            def profile(items):
                listing.write_text('# test\n-A\n+h_separator\n'+'\n'.join('+'+x for x in items)+'\n',encoding='utf-8-sig')
            profile(['탐색','other'])
            def state(ok=True,group='meshes'):
                r=run([EXE,listing,mods,game,overwrite,group],capture_output=True,timeout=15)
                self.assertEqual(ok,not r.returncode)
                if not ok:return
                v=json.loads(r.stdout)
                self.assertEqual(v['enabled'],2)
                return v
            state(False)
            mesh=tree/'가.nif'
            mesh.write_bytes(b'abc')
            initial=state()
            self.assertEqual(initial['files'],1)
            def unchanged(expected=True):
                self.assertEqual(state()['stamp']==initial['stamp'],expected)
            mesh.write_bytes(b'def')
            unchanged()
            mesh.write_bytes(b'defg')
            unchanged(False)
            mesh.write_bytes(b'abc')
            for p in (overlay,game/'MESHES',overwrite/'meshes'):
                p.mkdir(exist_ok=True)
                add=p/'파일.nif'
                add.write_bytes(b'xyz')
                self.assertEqual(state()['files'],2)
                unchanged(False)
                add.unlink()
                if p!=overlay:p.rmdir()
                unchanged()
            (overwrite/'unrelated.bin').write_bytes(b'ignored')
            unchanged()
            profile(['other','탐색'])
            unchanged(False)
            profile(['탐색','other'])
            unchanged()
            mesh.rename(tree/'나.nif')
            unchanged(False)
            state(False,'../')
            for other in ('..','./','missing','..\\parent'):
                profile(['탐색',other])
                state(False)
