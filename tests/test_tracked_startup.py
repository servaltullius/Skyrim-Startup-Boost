from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from startup.tracked.verify import decisions


class TrackedValidation(unittest.TestCase):
    def example(self,mode):
        rows=[]
        for phase in (1,2,3):
            for api in range(4):
                fields=[55,1,49,0,1,1,20,4,0,0,24,24 if mode==1 else 2,0,24 if mode==2 else 0]
                if not mode:fields=[55,0,49]+[0]*11
                rows.append(f'STARTUPTRACK1 22 {mode} {phase} {api} '+ ' '.join(map(str,fields)))
        rows.append(f'STARTUPTRACKEND1 22 {mode} 0')
        return '\n'.join(rows)

    def test_control(self):
        for mode in (0,1,2):
            x=decisions(self.example(mode),22,mode)['totals']
            self.assertEqual(x['total'],660)
            self.assertEqual(x['used'],288 if mode==2 else 0)
            self.assertEqual(x['checked'],[0,288,24][mode])

    def test_abort(self):
        for mode in (1,2):
            s=self.example(mode)
            for bad in (s[:-1],s+s,s.replace(' 20 4 ',' 20 5 '),s.replace(' 49 ',' 21 '),
                        s.replace(' 20 4 0 0 24',' 20 4 0 0 25'),s.replace(' 0 24\n',' 1 24\n'),
                        s.replace(' 24 24 0 0',' 24 21 0 0'),s.replace('24 2 0 24','24 0 0 24')):
                if bad!=s:
                    with self.assertRaises(ValueError):
                        decisions(bad,22,mode)
