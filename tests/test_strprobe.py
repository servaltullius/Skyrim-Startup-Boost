from startup.strprobe.verify import metrics,ROUTES
import unittest


class ProbeTest(unittest.TestCase):
    def setUp(self):
        self.counts=dict(ci_hits=1,ci_misses=1,hits=2,misses=1,calls=3)
        self.text='\n'.join(f'[00] [PoolWork1] kDataLoaded 41 {i} 1 0 1 5 5 10000000' for i in range(len(ROUTES)))

    def test_omitted_counts_not_double_counted(self):
        result=metrics(self.text,41,self.counts)
        self.assertEqual(result['ci_all'],5)
        self.assertEqual(result['cs_skipped'],6)
        self.assertEqual(result['cs_all'],result['cs_active']+result['cs_skipped'])
        self.assertIsNone(result['routes']['csNull']['estimated_work_ms'])

    def test_timing_scale(self):
        text=self.text.replace('41 9 1 0 1 5 5 10000000','41 9 8192 2700 128 640 15 10000000')
        hit=metrics(text,41,self.counts)['routes']['csHighSame']
        self.assertEqual(hit['estimated_work_ms'],4.096)
        self.assertEqual(hit['sample_max_us'],1.5)
        self.assertEqual(hit['sample_avg_ns'],500.0)

    def test_invalid(self):
        for line in (self.text+'\n'+self.text,self.text.replace('41 2 ','42 2 '),
                     self.text.replace('5 5 10000000','5 0 10000000'),self.text.replace('41 1 ','41 2 ')):
            with self.assertRaises(ValueError):
                metrics(line,41,self.counts)
        with self.assertRaises(ValueError):
            metrics(self.text,41,dict(self.counts,misses=99))
