"""An MO2 mapping may supply an INI only for the selected launch."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from startup.walkcache.mapper import Catalog,ROOTS
from startup.walkcache.inspect_cache import ENTRY
from startup.walkcache.render_mapper import script


class Mapper(unittest.TestCase):
    def setUp(self):
        work=TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.d=Path(work.name).resolve()
        if not self.d.as_posix().isascii():self.skipTest('provider requires ASCII')
        self.log=self.d/'CRDW.log'
        self.options=dict(storage=str(self.d),game=str(self.d/'game'),max_versions=2,log=str(self.log))
        self.app=self.d/'game'/'skse64_loader.exe'
        self.target=self.d/'original.ini'
        self.raw=b'ShowPopUp=b:false\nMode=s:ACCELERATE\nCacheDirectory=s:Data/SKSE/Plugins/\n'
        self.target.write_bytes(self.raw)
        self.key='f'*64
        self.plugin=Catalog(None,self.options,self.snapshot)

    def snapshot(self,org,opts):
        return self.key,dict(stamp=self.key),self.raw,self.target

    def set_mode(self,mode):
        self.plugin.request(self.app)
        r=self.plugin.choose()
        self.assertEqual(r['mode'],mode)
        if mode!='off':
            self.assertEqual(self.target,r['target'])
            self.assertIn(('Mode=s:'+mode).encode(),r['source'].read_bytes())
            self.assertIsNone(self.plugin.choose())
        self.assertEqual(self.target.read_bytes(),self.raw)
        return r

    def generate(self,salt=0,size=9,code=0,finish=True):
        r=self.set_mode('CACHE')
        path=r['source'].parent/'list'
        for root in ROOTS:
            entry=ENTRY.pack(('data\\'+root+'\\file').encode(),size)
            (path/('data_'+root+'_.cache')).write_bytes(entry[:81]+bytes([salt])+entry[82:])
        self.log.write_text('CRDW AE 1.1.5\n'+''.join('Opening: '+p.as_posix()+'\n' for p in path.iterdir()),'utf8')
        if finish:self.plugin.finish(self.app,code)
        return path

    def test_absent_binary_needs_actual_log(self):
        path=self.generate(finish=False)
        self.assertEqual(self.plugin.finish(self.d/'other.exe',0),'other')
        self.assertFalse((path.parent/'proof.json').exists())
        self.assertEqual(self.plugin.finish('',0),'verified')
        self.assertTrue((path.parent/'proof.json').exists())
        path=self.generate(finish=False)
        self.log.write_text(self.log.read_text('utf8').replace('data_grass','data_music'),'utf8')
        with self.assertRaises(ValueError):self.plugin.finish('',0)
        self.assertFalse((path.parent/'proof.json').exists())

    def test_stale_log(self):
        path=self.generate(finish=False)
        os.utime(self.log,(1000,1000))
        with self.assertRaises(ValueError):self.plugin.finish(self.app,0)
        self.assertFalse((path.parent/'proof.json').exists())

    def test_only_after_proof(self):
        self.assertIsNone(self.plugin.choose())
        self.plugin.request(self.app.with_name('SkyrimSE.exe'))
        self.assertIsNone(self.plugin.choose())
        self.plugin.request(self.d/self.app.name)
        self.assertIsNone(self.plugin.choose())
        first=self.generate(1)
        second=self.generate(2)
        self.assertNotEqual(first,second)
        self.assertEqual(self.set_mode('LOAD')['slot'],'two')
        self.plugin.finish(self.app,0)
        (self.d/'disabled').touch()
        self.set_mode('off')
        self.assertEqual(self.target.read_bytes(),self.raw)
        (self.d/'disabled').unlink()
        self.key='b'*64
        self.assertEqual(self.set_mode('CACHE')['slot'],'one')

    def test_corrupt(self):
        self.generate()
        p=self.generate(1)
        (p/'data_music_.cache').write_bytes(b'x')
        with self.assertRaises(ValueError):
            self.set_mode('LOAD')

    def test_different_records(self):
        self.generate(size=10)
        with self.assertRaises(ValueError):
            self.generate(size=11)
        with self.assertRaises(FileNotFoundError):
            self.set_mode('LOAD')

    def test_unsuccessful(self):
        self.generate(code=1)
        with self.assertRaises(FileNotFoundError):
            self.set_mode('LOAD')

    def test_changed_while_running(self):
        self.generate(finish=False)
        self.key='e'*64
        with self.assertRaises(ValueError):self.plugin.finish(self.app,0)
        self.assertEqual(self.target.read_bytes(),self.raw)

    def test_render(self):
        source=script(self.options)
        self.assertNotIn(b'from startup.',source)
        env=dict(__name__='StartupCatalog')
        exec(compile(source,'StartupCatalog.py','exec'),env)
        self.assertEqual(env['SETTINGS'],self.options)
        self.assertTrue(callable(env['createPlugin']))
