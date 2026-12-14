import unittest
from startup.stacks.activity import series


class ActivitySamples(unittest.TestCase):
    def test_boundary_assignment(self):
        stream=[(2, 10, [('ntdll.dll', 1), ('usvfs_x64.dll', 3)]),
                (2.5, 20, [('plugin.dll', 1)]),
                (3, 10, [('skyrimse.exe', 7)]),
                (3, 20, [('skyrimse.exe', 5)]),
                (4, 30, [('dxgi.dll', 8)])]
        r=series([2, 3, 4.125], ['a', 'b'], 10, 20, 3, stream)
        a,b=r['phases'].values()
        self.assertEqual(a['critical']['top'], {'VFS':1})
        self.assertEqual(a['others']['count'], 1)
        self.assertEqual(b['critical']['top'], {'skyrimse.exe':1})
        self.assertEqual(b['main_after_handoff']['count'], 1)
        self.assertEqual(b['others']['top'], {'graphics':1})
        self.assertEqual(r['seconds'][2]['duration'], .125)
        self.assertEqual(r['seconds'][1]['critical']['count'], 1)

    def test_bad_cut_or_sample(self):
        for cuts,tid,t in [([1,2,2], 11, 1), ([1,2,3], 10, 1),
                           ([1,2,3], 11, 3), ([1,2,3], 11, .99)]:
            with self.subTest(t=t,tid=tid), self.assertRaises(ValueError):
                series(cuts, ['a', 'b'], 10, tid, 2, [(t, 10, [('a',1)])])
