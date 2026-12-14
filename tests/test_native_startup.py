"""Private archive independent checks for shader and native startup audits."""
import hashlib,unittest
from pathlib import Path
from struct import pack
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'))
from shaders.review import decode
from wait.verify import validate
from bulk.verify import batches

def seal(data):
    return data+hashlib.sha256(data).digest()

class StartupGate(unittest.TestCase):
    def test_shader_archive(self):
        code=b'DXBC'+bytes(28)
        entry=bytes(32)+pack('<I',len(code))+code+pack('<I',0)
        single=pack('<II',0x31534353,1)+entry
        self.assertEqual(len(decode(seal(single))),1)
        for invalid in (seal(single)+b'-',seal(single[:-2]),seal(single+bytes(4)),
                        seal(pack('<II',0x31534353,2)+entry*2),seal(single.replace(b'DXBC',b'abcd'))):
            with self.subTest(size=len(invalid)):
                with self.assertRaises(ValueError):decode(invalid)

    def test_wait_scope(self):
        s='[I] InitWait1 pid=19 tid=330 fast=1 guard=1 calls=37 timeout=34 input=3 errors=0 cpu_us=40 wall_us=880'
        self.assertEqual(validate(s,330,19)['input'],3)
        for bad in ('fast=1','pid=19','guard=1','tid=330','calls=37','input=3','errors=0','cpu_us=40'):
            with self.subTest(bad=bad):
                with self.assertRaises((AssertionError,ValueError,RuntimeError)):
                    validate(s.replace(bad,bad.split('=')[0]+('=1' if bad=='errors=0' else '=0')),330,19)

    def test_bulk_coverage(self):
        log='STARTUPBULK1 10 33 2 1 302 13500 2 17 6 15 15 0 2 125 0 0\nSTARTUPBULKEND1 10 1 1\n'
        self.assertEqual(batches(log,10,1)['totals']['compared'],15)
        for a,b in [('15 15','15 14'),('0 2 125','1 2 125'),('0 2 125','0 1 125'),
                    ('10 1 1','10 2 1'),('10 1 1','10 1 2'),('125 0 0','125 1 0')]:
            with self.subTest(change=b):
                with self.assertRaises((AssertionError,ValueError,RuntimeError)):
                    batches(log.replace(a,b),10,1)

if __name__=='__main__':unittest.main()
