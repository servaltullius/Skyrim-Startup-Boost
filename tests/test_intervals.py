from unittest import TestCase
from startup.stacks.intervals import breakdown


class SampleIntervals(TestCase):
    def test_boundaries_worker_only_and_same_read(self):
        def stack(name):return [(name,0)]
        times=[(1,10,stack('A')),(1.01,10,stack('B')),
               (3,20,stack('C')),(3.1,20,stack('D')),
               (3.1,30,stack('E')),(3.2,30,stack('F')),
               (3.3,30,stack('G')),(3.2,10,stack('H')),
               (3.3,20,stack('I')),(4.5,20,stack('J'))]
        d=breakdown(times,1,5,10,20,2,[(3.05,'same_read'),(4,'X'),(4.5,None)])
        self.assertEqual(d['selected'],6)
        self.assertEqual(d['other'],3)
        gaps=d['gaps']
        self.assertEqual([g['ms'] for g in gaps],[1200,200,100])
        self.assertEqual(gaps[1]['observed'],'same_read')
        self.assertEqual(gaps[1]['groups'],{'F':1})
        self.assertEqual(gaps[0]['other'],0)
        self.assertEqual(gaps[2]['other'],0)
        self.assertFalse(any(g['before']=='B' for g in gaps))

    def test_incorrect_session_or_boundary(self):
        for args in [(1,1,[(3,'A'),(4,None)]),(10,20,[(3,'A'),(3,None)])]:
            with self.assertRaises(ValueError):
                breakdown([],0,5,args[0],args[1],2,args[2])
