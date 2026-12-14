from unittest import TestCase
from startup.stacks.critical import group,Samples,interval,boundary,PHASES


class StackBoundaries(TestCase):
    def test_one_group_per_sample_even_with_nested_files(self):
        f=[('ntdll.dll',81),('usvfs_x64.dll',9),('usvfs_x64.dll',2),('skyrimse.exe',5)]
        g=[('vcruntime140.dll',2),('gameplugin.dll',19),('skyrimse.exe',2)]
        self.assertEqual(group(f),'VFS')
        self.assertEqual(group(g),'gameplugin.dll')
        s=Samples()
        for st in (f,g):s.add(st)
        obj=s.report(True)
        self.assertEqual(obj['samples'],2)
        self.assertEqual(obj['vfs_frames'],1)
        self.assertEqual(obj['vfs'],{'0x9':1})
        self.assertEqual(dict(obj['inclusive'])['skyrimse.exe'],2)
        self.assertEqual(sum(c for _,c in obj['groups']),2)

    def test_boundaries_and_repeated_read_timestamp(self):
        t=list(range(len(PHASES)+1))
        for i,phase in enumerate(PHASES):
            self.assertEqual(boundary(t,i),phase)
            self.assertEqual(boundary(t,i+.999),phase)
        self.assertIsNone(boundary(t,t[-1]))
        self.assertIsNone(boundary(t,-1))
        events=[dict(utc_ns=i*10**9,plugin=str(j)) for j,i in enumerate((1,2,2,4))]
        self.assertEqual(interval(1,5,events)[1],['0','shared','shared','3'])
        with self.assertRaises(ValueError):interval(1,5,events[::-1])
        with self.assertRaises(ValueError):interval(1,3,events)
