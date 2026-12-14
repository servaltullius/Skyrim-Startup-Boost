import unittest
from pathlib import Path
from startup.ranks.measure import parse
from startup.ranks.prepare import SEARCH, report, container, node


def values():
    rows=[f'{group} {k} 11 8 10 1.062' for group in ('ordered','shuffled')
          for k in (0,1,2,2,1,0,2,1,0,0,1,2)]
    return '\n'.join(rows+['summary 23 0 200 142 111 29'])


class Hints(unittest.TestCase):
    def test_measure(self):
        doc=parse(values(),8)
        self.assertEqual(doc['verified_positions'],111)
        self.assertEqual(doc['results']['ordered']['median_ms']['original'],1.062)

    def test_reject(self):
        for x,y in [('23 0','22 0'),('23 0','23 1'),('142 111','110 111'),('1.062','nan'),
                    (' 11 8 10 ',' 11 8 9 '),('ordered 0','shuffled 0'),('11 8 10','11 12 10')]:
            with self.subTest(case=y):
                with self.assertRaises(ValueError):parse(values().replace(x,y,1),8)

    def test_scope(self):
        original='  const TreeT* operator->() const { return get(); }'
        src=container(original)
        for limit in ['m_rwHeldMode==0','!m_rwReadDepth','m_rwWriteDepth','state.fault.load']:
            self.assertIn(limit,src)
        self.assertNotIn('BORROW',src)
        self.assertIn('<true,false>',src)
        self.assertIn('<false,false>',src)
        self.assertIn('candidate==original',src)
        self.assertIn('return expected;',src)

    def test_pin_failure(self):
        for fn in (report,node,container):
            with self.assertRaises((ValueError,RuntimeError,AssertionError)):fn('changed input')
