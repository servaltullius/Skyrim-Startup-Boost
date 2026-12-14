import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'))
from shaders.compare import client


class ShaderMetricsTests(unittest.TestCase):
    def record(self,rows,count=3,check=False):
        return f'[I] CSSTART1 50 {str(check).lower()} {count}\n[I] CSEND1 {rows} '+64*'F'+'\n'

    def test_seed_handles_same_launch_duplicates(self):
        s=client(self.record('5 0 2 3 3 0 0 0 0 100 80 true',0),50,'fill')
        self.assertEqual(s['added'],3)

    def test_shadow(self):
        row='5 0 0 5 0 0 5 0 0 100 80 false'
        self.assertEqual(client(self.record(row,check=True),50,'check')['compared'],5)
        for changed in ('4 0 0','5 1 0','5 0 1'):
            with self.assertRaises(ValueError):
                client(self.record(row.replace('5 0 0 100',changed+' 100'),check=True),50,'check')

    def test_fast(self):
        text=self.record('5 0 5 0 0 0 0 0 0 15 0 false')
        self.assertEqual(client(text,50,'fast')['hits'],5)
        for invalid in (text+text,text.replace('5 0 5','5 0 4'),text.replace('50','32'),
                        text.replace('5 0 5','5 1 4'),text.replace('false F','true F')):
            with self.assertRaises(ValueError):
                client(invalid,50,'fast')



class PairedTrials(unittest.TestCase):
    def test_first_slow_trial_remains_in_report(self):
        from shaders.compare import summarize
        result=summarize([100,130,94,98,99,95])
        self.assertEqual(result['pairs'],[-30,4,4])
        self.assertLess(result['saved'],0)
        self.assertEqual(result['median_discovery'],99)
        self.assertEqual(result['median_shaders'],95)
        with self.assertRaises(ValueError):
            summarize([100,94,93,99])

