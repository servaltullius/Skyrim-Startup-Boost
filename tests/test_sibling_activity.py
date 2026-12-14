from datetime import datetime
import unittest
from startup.stacks.siblings import summary,stamp


class Siblings(unittest.TestCase):
    def setUp(self):
        self.data={'cores':[3,2,3,2],'samples':[
            [0,.2,[0,0,100,100]],[.2,.6,[100,50,30,40]],
            [.6,1.4,[70,80,60,80]],[1.4,1.6,[0,0,0,0]]]}

    def test_non_adjacent_and_partial(self):
        a=summary(self.data,0,.1,1.5)
        self.assertEqual(a,dict(cpu=0,sibling=2,measurements=2,sample_time=1.2,
                               selected_percent=80,sibling_percent=50,others_percent=68.33))

    def test_invalid_capture(self):
        for data in [dict(cores=[3,2,5,6]),dict(samples=[[0,.2,[50]*4]]),
                     dict(samples=[[0,1,[10]*4],[.9,2,[12]*4]]),
                     dict(samples=[[0,1,[10,20,101,30]]])]:
            with self.subTest(data=data):
                with self.assertRaises((AssertionError,RuntimeError,ValueError)):
                    summary({**self.data,**data},0,0,1.5)

    def test_overnight_and_ambiguous_times(self):
        ref='2026-12-12T23:59:58+09:00'
        capture='[00:00:01.010] [log] Schedule0 pid=11\n'
        self.assertAlmostEqual(stamp(capture,'Schedule0',ref),
                               datetime.fromisoformat(ref).timestamp()+3.01,places=5)
        for bad in ['',capture*2,capture.replace('00:00','10:01')]:
            with self.assertRaises((AssertionError,RuntimeError,ValueError)):
                stamp(bad,'Schedule0',ref)
