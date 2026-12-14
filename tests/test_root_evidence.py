import unittest
from startup.rootcheck.verify import result


class RootEvidence(unittest.TestCase):
    def line(self, values):
        return 'STARTUPROOT1 '+' '.join(map(str,values))

    def test_modes(self):
        off=[15,0]+[0]*13
        self.assertFalse(result(self.line(off),15,0)['fast'])
        self.assertFalse(result('STARTUPROOT1 15 1 1 4 3 0 0 90 80 0 55 80 0 0 1',15,1)['fast'])
        self.assertTrue(result('STARTUPROOT1 15 2 1 4 3 1 0 90 80 23 55 57 0 0 1',15,2)['fast'])
        off[7]=12
        with self.assertRaises(ValueError):result(self.line(off),15,0)

    def test_raw_generations(self):
        def verify(v,mode=2):
            return result('STARTUPRAW1 '+' '.join(map(str,v)),15,mode,raw=True)
        ok=[15,2,1,79,4,1,0,200,120,73,90,47,0,0,21]
        self.assertTrue(verify(ok)['fast'])
        self.assertFalse(verify([15,1,1,79,4,1,0,200,120,0,90,120,0,0,21],1)['fast'])
        with self.assertRaises(ValueError):
            result(self.line(ok),15,2,raw=True)
        for pos,value in [(5,0),(5,34),(3,129),(12,1),(13,1),(6,1),(3,201)]:
            v=ok.copy()
            v[pos]=value
            with self.assertRaises(ValueError):verify(v)
        with self.assertRaises(ValueError):
            verify([15,2,1,1,1,0,0,200,120,113,90,7,0,0,21])
        with self.assertRaises(ValueError):
            verify([15,2,1,1,1,0,0,1050,1025,1017,90,8,0,0,21])

    def test_flags(self):
        ok=[15,2,1,4,3,0,0,90,80,23,55,57,0,0,1]
        for pos,other in enumerate([4,1,0,2,0,2,5,80,70,0,91,50,1,1,11]):
            v=ok.copy()
            v[pos]=other
            with self.subTest(pos=pos):
                with self.assertRaises(ValueError):result(self.line(v),15,2)
        for row in ('',self.line(ok[:-1]),self.line(ok)+'\n'+self.line(ok)):
            with self.assertRaises(ValueError):result(row,15,2)
