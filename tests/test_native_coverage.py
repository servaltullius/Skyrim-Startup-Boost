import struct
import unittest
from startup.stacks.native_coverage import decode, classify


def payload(rows):
    return struct.pack('<6I12sII',2,1,6,1170,0,12,b'SkyrimSE.exe',8,len(rows))+b''.join(rows)


class NativeCoverage(unittest.TestCase):
    def test_deltas_and_pointer_units(self):
        data=payload([struct.pack('<BQQ',0,905,807),
                      b'\x91',struct.pack('<BBH',0x42,10,100),
                      struct.pack('<BBH',0x53,1,5),
                      struct.pack('<BHB',0xa4,300,2),
                      struct.pack('<BHB',0x35,101,7),
                      struct.pack('<BHH',0x66,15,13),
                      struct.pack('<BII',0x77,120000,81000)])
        self.assertEqual(decode(data),{905:807,906:808,916:908,915:903,
                                       1215:912,1114:905,15:13,120000:81000})

    def test_corruption_is_not_guessed(self):
        one=payload([b'\x11'])
        for data in (b'',one+b'\x01',one[:-1],payload([b'\x11',b'\x12\x00']),
                     payload([b'\x18']),payload([b'\x60\x00']),payload([b'\x13\x05'])):
            with self.assertRaises(ValueError):decode(data)

    def test_no_fuzzy_matching(self):
        rows={'0x01':3,'0x20':5,'0x31':1,'0x40':15}
        d=classify(rows,{32:31,49:47,64:63}.get,{31:[22,23],63:[1]})
        self.assertEqual(d['top'],{'1':15})
        self.assertEqual(d['total'],24)
        self.assertEqual(d['unmatched'],dict(no_unwind_range=3,no_exact_id=1,multiple_ids=5))
