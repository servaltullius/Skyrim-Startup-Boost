import unittest
from collections import Counter
from startup.stacks.vfs_ownership import MODULE,PHASES,owner,partition,collect


class Ownership(unittest.TestCase):
    def test_only_verified_calls(self):
        sites={'example.cpp:36':'directory query'}
        self.assertEqual(owner(MODULE,0,'example.cpp:36:0',sites),('in_vfs',None))
        self.assertEqual(owner('ntdll.dll',1,'example.cpp:36:0',sites),('at_system_call','directory query'))
        for name,loc in [('ntdll.dll','example.cpp:37:0'),('ntdll.dll','example.cpp:36'),
                         ('ucrtbase.dll','example.cpp:36:0'),('ntdll.dll','unknown:0:0')]:
            self.assertEqual(owner(name,1,loc,sites),('other_callee',None))
        with self.assertRaises(ValueError):owner('kernel32.dll',0,'example.cpp:36:0',sites)

    def fixture(self):
        samples=[]
        for phase in PHASES:
            for stack in [[('ntdll.dll',11),(MODULE,22),(MODULE,111)],
                          [(MODULE,44),('skyrimse.exe',11)],
                          [('skyrimse.exe',33),(MODULE,99)]]:
                samples.append((phase,stack))
        return samples,{k:dict(samples=3,exclusive={'VFS':2}) for k in PHASES}

    def test_no_double_count_or_launcher_overlap(self):
        rows,n=collect(*self.fixture())
        self.assertEqual(n,Counter(dict.fromkeys(PHASES,3)))
        self.assertEqual(set(x[-1] for x in rows),{21,44})
        result=partition(rows,n,{21:('open','site:2:0'),44:('compute','site:5:0')},{'site:2':'open'})
        self.assertEqual(result['game']['assigned'],8)
        self.assertEqual(result['game']['total'],12)
        self.assertEqual(result['game']['calls'],{'open':4})
        self.assertEqual(result['game']['samples']['in_vfs'],4)
        self.assertEqual(result['launcher']['assigned'],2)

    def test_reject_incomplete_or_changed_sources(self):
        samples,old=self.fixture()
        with self.assertRaises(ValueError):collect(samples[:-1],old)
        old['pre']['exclusive']['VFS']=1
        with self.assertRaises(ValueError):collect(samples,old)

if __name__=='__main__': unittest.main()
