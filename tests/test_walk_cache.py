import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from startup.walkcache.config import material,prepare
from startup.walkcache.snapshot import digest
from startup.walkcache.inspect_cache import scan,equivalent,ENTRY


class Paths(unittest.TestCase):
    def test_order_and_padding(self):
        with TemporaryDirectory() as t:
            d=Path(t)
            file=d/'data_test_.cache'
            a=ENTRY.pack(b'data\\TEST\\a',4)
            b=ENTRY.pack(b'data\\TEST\\b',3)
            file.write_bytes(a+b)
            before=scan(d)
            file.write_bytes(a[:80]+b'X'+a[81:]+b)
            self.assertTrue(equivalent(before,scan(d)))
            self.assertNotEqual(before,scan(d))
            file.write_bytes(b+a)
            self.assertFalse(equivalent(before,scan(d)))
            file.write_bytes(a+ENTRY.pack(b'data\\TEST\\b',4))
            self.assertFalse(equivalent(before,scan(d)))
            for raw in (a[:-1],b'',b'x'*ENTRY.size,ENTRY.pack(b'data\\TEST\\..\\b',1),
                        ENTRY.pack(b'data\\other\\b',1),ENTRY.pack(b'X:\\bad',1)):
                file.write_bytes(raw)
                with self.assertRaises(ValueError):scan(d)

    def test_own_output(self):
        with TemporaryDirectory() as t:
            p=Path(t).resolve()
            original=b'ShowPopUp=b:false\r\nMode=s:ACCELERATE\r\nCacheDirectory=s:Data/SKSE/Plugins/\r\n'
            ini=p/'p.ini'
            ini.write_bytes(original)
            base=p/'new set'
            if not base.as_posix().isascii():self.skipTest('test needs ASCII cache folder')
            prepare(ini,base)
            self.assertEqual(ini.read_bytes(),original)
            self.assertIn(b'Mode=s:LOAD\r\n',(base/'first-LOAD.ini').read_bytes())
            self.assertIn(b'new set/second/',(base/'second-CACHE.ini').read_bytes())
            with self.assertRaises(FileExistsError):prepare(ini,base)
            with self.assertRaises(ValueError):material(original,p/'a;b',b'CACHE')
            with self.assertRaises(ValueError):material(original,p/'test',b'INVALID')

    def test_metadata(self):
        with TemporaryDirectory() as t:
            top=Path(t)
            src=top/'mods'/'a'/'Meshes'
            profile=top/'profiles'/'test'
            for p in [profile,top/'Stock Game'/'Data',src,top/'mods'/'b',top/'overwrite']:
                p.mkdir(parents=True)
            modlist=profile/'modlist.txt'
            modlist.write_text('+a\n+b\n',encoding='utf-8-sig')
            a=src/'장비.nif'
            a.write_bytes(b'abc')
            def state():
                return digest(top,'test',['meshes'])['stamp']
            value=state()
            a.write_bytes(b'012')
            self.assertEqual(state(),value)
            a.write_bytes(b'abcd')
            self.assertNotEqual(state(),value)
            a.write_bytes(b'abc')
            modlist.write_text('+b\n+a\n',encoding='utf-8-sig')
            self.assertNotEqual(state(),value)
            modlist.write_text('+a\n+b\n',encoding='utf-8-sig')
            self.assertEqual(state(),value)
            a.rename(src/'model.nif')
            self.assertNotEqual(state(),value)
