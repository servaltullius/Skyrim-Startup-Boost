from unittest import TestCase
from startup.stacks.layout import classify,NAMES
from startup.combo.verify_unified import verify_client

class ProfileLayout(TestCase):
    def test_ranges(self):
        def slot(y):
            return [(5,95,NAMES[0]),(y,y+200,NAMES[1].upper())]
        self.assertEqual(classify(slot(137))['category'],'near')
        self.assertEqual(classify(slot(2**31+200))['category'],'far')
        self.assertEqual(classify(slot(2**31))['category'],'boundary')
        for invalid in [[],slot(42),slot(150)[:1],slot(129)+slot(500)]:
            with self.assertRaises(ValueError):classify(invalid)

    def test_session(self):
        def sample(phase,source,near='true',size=0,tid=22,pid=12):
            return ('[10:10:10.100] [22] [I] SkyrimStartupForms v0-1-3-0\n'
                    f'[10:10:10.101] [22] [I] STARTUPPREP1 {pid} {tid} {phase} {source}\n'
                    f'[10:10:10.101] [22] [I] STARTUPLINK1 12 {near} {size}\n')
        read=lambda text:verify_client(text,'SkyrimStartupForms',12,True,True)
        self.assertEqual(read(sample(1,1))['bytes'],0)
        self.assertEqual(read(sample(2,2,'false',14))['source'],2)
        for phase in (3,4):
            self.assertEqual(read(sample(phase,3,'false',14))['phase'],phase)
        for invalid in (sample(0,1),sample(2,2),sample(1,1,'false',14),sample(3,2,'false',14),
                        sample(1,1,tid=24),sample(1,1,pid=5),sample(1,1)*2,sample(1,1)+'idle:',
                        sample(1,1).replace('STARTUPPREP1','SKIP')):
            with self.assertRaises(ValueError):read(invalid)
