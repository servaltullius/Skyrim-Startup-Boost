"""Malformed or incomplete CPU-clock logs must not be used as timing results."""
import unittest
from startup.vfsbudget.verify import parse,totals

TEXT="""[one] IOSTAGE1 8 92 1 9 3 2 4 15000 3 11000
[two] IOSTAGE1 8 45 2 2 0 1 8 20000 8 13500
[three] IOSTAGE1 8 45 3 2 4 3 1 100 0 0
[end] IOEND1 8 92 45 10000000 3 13 2 500 0
"""


class FileTimes(unittest.TestCase):
    def test_totals(self):
        data=parse(TEXT,8,45,92)
        self.assertEqual(data['calls'],13)
        self.assertEqual(data['other_us'],50)
        out=totals(data)
        self.assertEqual(out['main miss_nested']['inside_us'],1100)
        self.assertEqual(out['worker sum']['us'],2010)
        self.assertEqual(out['worker miss_existing_negative']['timed'],0)
        self.assertEqual(out['worker create']['n'],9)

    def test_contamination_and_loss(self):
        for bad in [TEXT[12:],TEXT+TEXT,TEXT.replace('45 3 2','45 3 29'),
                    TEXT.replace(' 2 500 0',' 2 500 1'),TEXT.replace('15000','10000'),
                    TEXT.replace(' 8 20000 8',' 8 20000 9'),TEXT.replace('3 13 2','3 10 2'),
                    TEXT.replace('1 8 45 3','1 11 45 3'),TEXT.replace('1 8 92','1 8 44')]:
            with self.assertRaises(ValueError):parse(bad,8,45,92)
        for pid,worker in ((9,45),(8,92),(8,41)):
            with self.assertRaises(ValueError):parse(TEXT,pid,worker,92)

    def test_conditional(self):
        from startup.vfsbudget.prepare import instrument_pairs
        s='if (reroute.wasRerouted())\n    PRE_REALCALL\n  res = get();\n  POST_REALCALL;\n'
        self.assertEqual(instrument_pairs(s),'if (reroute.wasRerouted())\n'
            '    { ::startup::budget::realBegin(); PRE_REALCALL }\n  res = get();\n'
            '  { POST_REALCALL ::startup::budget::realEnd(); }\n')
