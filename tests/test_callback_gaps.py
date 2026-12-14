from copy import deepcopy
import unittest
from startup.stacks.gaps import summarize


class Timing(unittest.TestCase):
    def setUp(self):
        self.run=dict(label='B1',elapsed=0.03,cpu_s=0.025,rows=[
            dict(plugin='one.dll',observed_ms=10,cpu_ms=15),
            dict(plugin='two.dll',observed_ms=20,cpu_ms=10)])
        self.second=deepcopy(self.run)
        self.second['label']='B2'

    def test_do_not_inflate_differences(self):
        result=summarize([self.run],['B1'])
        self.assertEqual(result['means']['gap'],.005)
        self.assertEqual([e['residual_ms'] for e in result['callbacks']],[-5,10])

    def test_reject_changed_order(self):
        self.second['rows'].reverse()
        with self.assertRaises(ValueError):summarize([self.run,self.second],['B1','B2'])

    def test_reject_ambiguous_inputs(self):
        with self.assertRaises(ValueError):summarize([self.run],['B1','B2'])
        self.run['rows'][0]['plugin']='TWO.dll'
        with self.assertRaises(ValueError):summarize([self.run],['B1'])

    def test_robust_per_callback_difference(self):
        self.second['rows'][0]['cpu_ms']=0
        report=summarize([self.run,self.second],['B1','B2'])
        self.assertEqual(report['callbacks'][0]['residual_ms'],2.5)
