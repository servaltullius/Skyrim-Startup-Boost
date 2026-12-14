import unittest
from startup.fileclasses.verify import parse,ranking,summarize
from startup.fileclasses.render import script, PIN


def fixture():
    return '\n'.join((
        'STARTUPFC1 3 8 0 0 9 7 1 20 90 10 20 10 60 0 0',
        'STARTUPFC1 3 8 0 1 4 7 1 20 80 9 20 10 50 0 1',
        'STARTUPFC1 3 12 3 0 14 0 0 1 7 7 0 0 0 0 2',
        'STARTUPFCEND1 3 8 12 1000 50 100 200 300 450 3 43 2 0 0'))


def sample(s=None):
    return parse(s or fixture(),3,8,12,.42)


class FileClasses(unittest.TestCase):
    def test_aggregate(self):
        r=sample()
        self.assertEqual(summarize(r),dict(main_early=dict(count=20,ms=90),loader_later=dict(count=1,ms=7)))
        self.assertTrue(r['rows'][1]['nested'])
        self.assertEqual(r['rows'][1]['topic'],'Ini')
        self.assertEqual(r['durations']['early'],.05)
        a=ranking([dict(r,label='B3'),dict(r,label='B4')])
        self.assertEqual(len(a),2)
        self.assertEqual(a[0]['repeat_ms'],30)
        self.assertIsNone(a[1]['repeat_ms'])

    def test_identity_and_incomplete(self):
        src=fixture()
        for line in (src+src,src.partition('\n')[2],src.rpartition('\n')[0],
                     src.replace('3 43 2','3 42 2'),src.replace('20 10 60','20 21 60'),
                     src.replace('END1 3','END1 5'),src.replace('2 0 0','2 0 1'),
                     src.replace('0 0 9 7','0 1 9 7'),src.replace('1 4 7','1 4 99')):
            with self.subTest(line=line),self.assertRaises(ValueError):sample(line)

    def test_overflow_is_not_a_repeat(self):
        r=sample(fixture().replace('10 60 0 0','10 60 2 0').replace('43 2 0 0','43 2 2 0'))
        self.assertIsNone(ranking([dict(r,label='B3'),dict(r,label='B4')])[0]['repeat_ms'])

    def test_clock_and_nested(self):
        for src in (fixture().replace('90 10','410 25'),fixture().replace('80 9','91 9'),
                    fixture().replace('300 450','300 551'),fixture().replace('100 200','100 99')):
            with self.subTest(case=src),self.assertRaises(ValueError):sample(src)

    def test_catalog_binding(self):
        self.assertEqual(script(None).count(PIN.encode()),1)
