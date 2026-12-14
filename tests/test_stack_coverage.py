import unittest
from startup.stacks.coverage import summarize
from startup.stacks.extract import Maps


class Coverage(unittest.TestCase):
    def setUp(self):
        self.maps=Maps({(100,200,'game'),(200,300,'library')})
        self.bounds=[0,1,2,3,4,5]

    def test_skipped_vs_cpu(self):
        high=2**63+13
        result=summarize(self.maps,[(0,7,high,[]),(5,7,high,[high,100,234,156]),
                        (50,7,300,[]),(70,7,120,[])],7,0,self.bounds)['game_start']
        self.assertEqual([result[k] for k in ('samples','walk','kernel_pc','kernel_no_walk',
                          'mapped_pc','omitted','deep')],[4,1,2,1,1,2,1])

    def test_floor_end_and_owner(self):
        result=summarize(self.maps,[(1000000,7,110,[]),(1000001,8,110,[]),
                                   (5000000,7,111,[]),(-1,7,110,[])],7,0,self.bounds)
        self.assertEqual(sum(c['samples'] for c in result.values()),1)
        self.assertEqual(result['plugin_setup']['samples'],1)

    def test_ambiguous_address(self):
        m=Maps({(100,250,'a'),(200,270,'b'),(300,470,'c')})
        c=summarize(m,[(7,1,240,[]),(10,1,240,[240,301])],1,0,self.bounds)['game_start']
        self.assertEqual(c['omitted'],1)
        self.assertEqual(c['mapped_pc'],0)

    def test_stale_boundaries(self):
        with self.assertRaises(ValueError):
            summarize(self.maps,[],1,1,[0,1,2,3,3,4])
