import unittest
from startup.stacks.callback_gaps import scan,direct


def event(name,t,wall,shared=False):
    return dict(plugin=name,utc_ns=int(t*1e6),observed_ms=wall,cpu_ms=2.0,
                min_ms=max(0,wall-1),max_ms=wall+1,same_read=shared)


def resolve(name,off):
    return {'lock'} if off==1 else set()


class Delays(unittest.TestCase):
    def test_selects_loader_and_current_workers(self):
        e=[event('a.dll',1000,700),event('b.dll',1700,140)]
        rows=[(1.05,3,[('ntdll.dll',1),('A.dll',1)]),
              (1.39,9,[('OTHER.dll',0)]),(1.13,2,[('a.dll',1)]),
              (1.7,2,[('b.dll',2)]),(1.84,3,[('b.dll',1)])]
        a,b=scan(e,rows,2,resolve)
        self.assertEqual((a['loader'],a['workers'],a['threads']),(1,1,1))
        self.assertEqual(a['operations']['lock'],1)
        self.assertEqual(a['longest'],dict(ms=570,begin=130,end=700))
        self.assertEqual(b['loader'],1)
        self.assertEqual(b['workers'],0)
        self.assertTrue(b['isolated'])

    def test_shared_boundary_and_no_samples(self):
        e=[event('first',1000,0,True),event('second',1000,300),event('third',1300,200)]
        a,b=scan(e,[(1.1,4,[('first',0)]),(1.11,3,[('second',0)])],2,resolve)
        self.assertEqual(a['group'],['first','second'])
        self.assertFalse(a['isolated'])
        self.assertEqual(a['workers'],1)
        self.assertIsNone(b['longest'])
        self.assertIsNone(b['tail'])
        w=direct([dict(label='x',rows=e,elapsed=.5)])
        self.assertEqual([v['clear']for v in w['callbacks']],[0,1])

    def test_short_interval_is_skipped(self):
        self.assertEqual(scan([event('a',1000,22)],[],2,resolve),[])

    def test_no_duplicate_loader_and_interior_gap(self):
        samples=[(1+ms/1000,5,[('q',0)]) for ms in (390,45,50,355)]
        a,=scan([event('q',1000,460)],samples,5,resolve)
        self.assertEqual((a['workers'],a['loader']),(0,4))
        self.assertEqual(a['longest'],dict(ms=305,begin=50,end=355))

    def test_invalid(self):
        with self.assertRaises((ValueError,AssertionError,RuntimeError)):
            scan([event('a',1000,450),event('b',1300,201)],[],2,resolve)
        with self.assertRaises((ValueError,AssertionError,RuntimeError)):
            direct([dict(rows=[event('a',1000,300)]),dict(rows=[event('c',1000,300)])])
