import struct
import unittest
import zlib
from startup.stacks import review_ranges as ranges
from startup.stacks.font_inventory import analyze


def movie(data=b'',compressed=False):
    body=b'\x08\x00\x00\x0c\x01\x00'+data+b'\0\0'
    fmt=b'CWS' if compressed else b'FWS'
    return struct.pack('<3sBI',fmt,9,len(body)+8)+(zlib.compress(body) if compressed else body)


def tag(kind, data, extended=False):
    head=struct.pack('<H',kind<<6|(63 if extended else len(data)))
    return head + (struct.pack('<I',len(data)) if extended else b'') + data


class SampleReview(unittest.TestCase):
    def test_ancestry_is_not_exclusive_time(self):
        b=ranges.Budget()
        b.record(.1, ranges.GAME,'unclassified',[87619,87619,13753])
        b.record(.4, 'decompression','unclassified',[87619,None])
        b.record(.5, 'VFS','files',[])
        x=b.report(3)
        self.assertEqual(x['selected'][87619]['samples'],2)
        self.assertEqual(x['selected'][87619]['maximum_gap_ms'],300)
        self.assertEqual(sum(x['exclusive'].values()),3)
        self.assertEqual(x['no_game_frame'],{'VFS':1})
        self.assertEqual(x['game_leaf'][0],dict(key=87619,count=1))
        with self.assertRaises(ValueError):
            b.report(2)

    def test_no_guess_for_missing_or_ambiguous_label(self):
        self.assertEqual(ranges.labels(b'1\n11 x\n11 other\n18 t\n18 t\n'),{18:'t'})
        for raw in (b'',b'2\n1 sample',b'1\nabc x',b'1\n1 '):
            with self.assertRaises(ValueError):
                ranges.labels(raw)
        b=ranges.Budget()
        b.record(.7,ranges.GAME,'lock',[None,13129])
        self.assertEqual(b.report(1)['game_leaf'],[dict(key=0,count=1)])
        with self.assertRaises(ValueError):b.record(.2,ranges.GAME,'lock',[13129])

    def test_font_coverage_is_identical(self):
        font=b'\x01\0\0\0\x03XYZ\x07\0'
        data=tag(48,font)+tag(75,font,True)+tag(1,b'')
        for compressed in (False,True):
            result=analyze(movie(data,compressed))
            self.assertEqual(result['definitions'],2)
            self.assertEqual(result['glyph_entries'],14)
            self.assertEqual(result['font_bytes'],2*len(font))

    def test_damaged_input_never_publishes_an_inventory(self):
        for bad in (b'',movie(b'\0'),movie(tag(48,b'abc')),movie(tag(75,b'\0'*4+b'\xff\0\0')),
                    movie(b'\x00\x00'),movie()[:-1],movie(b'',True)+b'\x00',movie(b'',True)[:-1]):
            with self.assertRaises((ValueError,zlib.error)):analyze(bad)
