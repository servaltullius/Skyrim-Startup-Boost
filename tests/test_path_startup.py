from pathlib import Path
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from startup.paths.verify import decisions


class PathValidation(unittest.TestCase):
    def example(self,mode):
        rows=[]
        for phase in (1,2,3):
            for api in range(4):
                fields=[45,0,1,5,6,1,6,0,0,2,24 if mode else 0,24 if mode==1 else 0,0,24 if mode==2 else 0]
                rows.append(f'STARTUPPATH1 45 {mode} {phase} {api} '+ ' '.join(map(str,fields)))
        rows.append(f'STARTUPPATHEND1 45 {mode} 0')
        return '\n'.join(rows)

    def test_modes(self):
        for mode in (0,1,2):
            counts=decisions(self.example(mode),45,mode)['totals']
            self.assertEqual(counts['total'],540)
            self.assertEqual(counts['checked'],288 if mode==1 else 0)
            self.assertEqual(counts['used'],288 if mode==2 else 0)

    def test_no_silent_missing_phases_or_partial_control(self):
        s=self.example(1)
        for invalid in (s[:-1],s.split('\n',1)[1],s+s,s.replace('24 24 0 0','24 21 0 0'),
                        s.replace('24 24 0 0','24 24 1 0'),s.replace('24 24 0 0','24 24 0 1')):
            with self.assertRaises(ValueError):
                decisions(invalid,45,1)
        for pid,mode in ((44,1),(45,2),(45,3)):
            with self.assertRaises(ValueError):
                decisions(s,pid,mode)
