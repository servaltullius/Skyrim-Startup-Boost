import tempfile
from pathlib import Path
import unittest
from struct import pack
import zlib

from startup.outlines.profile import glyphs
from startup.outlines.verify import validate


class Outlines(unittest.TestCase):
    def test_glyph_offset_bit_is_distinct_from_wide_codes(self):
        for tag in (48,75):
            for flag in (0,4,8,12):
                with self.subTest(tag=tag,flag=flag),tempfile.TemporaryDirectory() as t:
                    wide=bool(flag&8)
                    off=12 if wide else 6
                    table=pack('<III' if wide else '<HHH',off,off+2,off+5)
                    raw=pack('<HBBBH',7,flag,0,0,2)+table+b'abxyz'
                    body=b'\x08\x00'+bytes(4)+pack('<H',(tag<<6)|len(raw))+raw+b'\x00\x00'
                    for sig in (b'CWS',b'FWS'):
                        p=Path(t)/'sample.swf'
                        p.write_bytes(sig+b'\x09'+pack('<I',8+len(body))+(zlib.compress(body) if sig==b'CWS' else body))
                        self.assertEqual(list(glyphs(p)),[b'ab',b'xyz'])

    def test_audit(self):
        x=dict(mode=2,pid=8,main=17,armed=1,error=0,calls=99,started=98,other=0,
            layoutMiss=2,packed=96,candidates=95,checked=95,used=0,different=0,reentry=0,edges=960,
            lines=160,curves=800,paths=100,bytes=8000,records=1250,validation=1250,
            collapsed=0,passed=95,order=192123456,ns=123)
        self.assertFalse(validate(x,2,8,17)['fast'])
        fast=dict(x,mode=3,checked=29,used=66,collapsed=566,validation=684)
        self.assertTrue(validate(fast,3,8,17,x)['fast'])
        self.assertTrue(validate(dict(fast,other=15),3,8,17,dict(x,other=15))['fast'])
        with self.assertRaises(ValueError):validate(dict(fast,other=14),3,8,17,dict(x,other=15))
        for k in ('mode','pid','main','armed','other','layoutMiss','packed','candidates','checked','used',
            'different','edges','paths','validation','collapsed','passed','order','error','reentry'):
            with self.subTest(k=k):
                with self.assertRaises(ValueError):
                    validate(dict(fast,**{k:fast[k]+1}),3,8,17,x)
