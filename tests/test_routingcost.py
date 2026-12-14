import unittest
from startup.routingcost.verify import parse,summary,measure


def raw():
    return ('STARTUPRC1 9 11 1 2 0 1 2 4 1 5 10 12 4 0\n'
            'STARTUPRC1 9 12 2 1 1 1 2 3 0 2 16 22 15 1\n'
            'STARTUPRCEND1 9 11 12 100 1 21 41 71 92 2 9 2 0\n')


def run(body):
    return parse(body,9,11,12,1.0)


class Routing(unittest.TestCase):
    def test_classification(self):
        doc=run(raw())
        self.assertEqual({r['role']for r in doc['rows']},{'main','loader'})
        self.assertEqual(doc['rows'][0]['extension'],'Archive')
        self.assertEqual(doc['rows'][1]['physical_ms'],220)
        self.assertEqual(doc['rows'][0]['shape'],'data')
        self.assertEqual(len(summary(doc)),2)

    def test_lost_or_cross_launch(self):
        for a,b in [('9 2 0','9 2 1'),('9 11 12','9 11 13'),('9 11 1 2 0','9 11 1 7 0'),
                    ('9 12 2','8 12 2'),('2 9 2 0','2 10 2 0'),('2 16 22 15','2 16 22 24')]:
            with self.subTest(item=a),self.assertRaises(Exception):run(raw().replace(a,b))

    def test_no_duplicate_or_double_count(self):
        for data in [raw().replace('9 12 2 1 1 1 2 3 0','9 11 1 2 0 1 2 4 1'),
                     raw().replace('2 16 22','2 80 22'),raw()+raw()]:
            with self.assertRaises(Exception):run(data)

    def test_repeated_cost_is_per_launch(self):
        first=dict(tag='B3',**run(raw()))
        second=dict(tag='B4',rows=first['rows'][1:])
        stats=measure([first,second])['totals']
        self.assertEqual(stats['main_direct']['physical_ms'],60)
        self.assertEqual(stats['loader_open']['physical_ms'],220)
        self.assertEqual(stats['loader_no_file']['physical_ms'],0)
