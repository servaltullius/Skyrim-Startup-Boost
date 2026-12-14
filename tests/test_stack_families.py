import unittest
from startup.stacks.families import data,table


class Families(unittest.TestCase):
    def test_unique_exact_match(self):
        self.assertEqual(table({23:341,24:1000,25:341,26:501},{340:460,341:490,501:520,700:1000}),
                         {501:26})

    def test_recursive_and_nested(self):
        rows=[(1,[42,42,81],'a'),(2,[81],'a'),(3.5,[None,84],'b'),(3,[81,42],'a')]
        x=data(rows,[42,81])
        self.assertEqual(x['inclusive'],{42:2,81:3})
        self.assertEqual(x['all_modules'],{'a':3,'b':1})
        self.assertEqual(x['families']['42'],{'samples':2,'modules':{'a':2},'span':2})
        self.assertEqual(x['families']['81']['samples'],1)
        self.assertEqual(x['families']['other']['samples'],1)
        self.assertEqual(x['samples'],sum(v['samples'] for v in x['families'].values()))

    def test_empty(self):
        with self.assertRaises((ValueError,AssertionError,RuntimeError)):data([],[])
