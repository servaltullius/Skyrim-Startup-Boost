import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from startup.attributes.verify import parse


class NativeStat(unittest.TestCase):
    def fixture(self,mode):
        rows=[]
        for stage in range(1,4):
            for kind in range(2):
                n=64 if mode==2 else 0
                values=[200,130,122,66,66,122-n,0,0,0,0,0,n] if mode else [200]+[0]*11
                rows.append(" ".join(map(str,["STARTUPSTAT2",201,mode,stage,kind,*values])))
        return "\n".join(rows+[f"STARTUPSTATEND2 201 {mode} 0"])

    def test_audit_all(self):
        s=parse(self.fixture(1),201,1)['totals']
        self.assertEqual(s['eligible'],396)
        self.assertEqual(s['served'],0)
        self.assertEqual(s['records'],s['observed'])

    def test_repeat(self):
        s=parse(self.fixture(2),201,2)['totals']
        self.assertEqual(s['eligible']-s['served'],12)
        self.assertEqual(s['served'],384)

    def test_fails_closed(self):
        off=self.fixture(0)
        self.assertEqual(parse(off,201,0)['totals']['records'],0)
        s=self.fixture(2)
        for invalid in (s[:-1]+'1',s.replace(' 58 ',' 59 ',1),
                        s.replace(' 58 ',' 57 ',1).replace(' 64\n',' 65\n',1),
                        s.replace(' 2 1 0 200',' 2 1 1 200',1),s[s.index('\n'):],off,s+'\n'+s):
            with self.assertRaises((AssertionError,RuntimeError,ValueError)):parse(invalid,201,2)


if __name__=='__main__':unittest.main()
