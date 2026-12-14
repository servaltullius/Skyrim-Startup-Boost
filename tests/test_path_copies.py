import unittest
from startup.pathcopies.report import fold
from startup.pathcopies.prepare import count


class PathReplay(unittest.TestCase):
    def test_incomplete_duplicate_and_inconsistent(self):
        rows=[f'{n} {i} 15 5 20' for n in (78,168,340) for i in range(10)]
        self.assertEqual(fold('\n'.join(rows))[78]['saved_us'],10)
        for bad in (rows[:-1],rows+[rows[0]],rows[:-1]+['340 9 9 5 26'],rows[:-1]+['340 9 1 -5 20']):
            with self.assertRaises(ValueError):
                fold('\n'.join(bad))

    def test_mapped_only(self):
        row=dict(operation='create',route='mapped_top',thread='worker',n=2,result='success',us=3.0,inside_us=2.0,timed=2)
        doc=dict(main=1,loader=2,calls=6,rows=[row,dict(row,route='top'),dict(row,operation='list')])
        report=count(doc)
        self.assertEqual((report['calls'],report['mapped_calls'],report['native_us']),(4,2,4))
        doc['calls']=7
        with self.assertRaises(ValueError):
            count(doc)
