import unittest
from startup.ordered.verify import counters,K,P
from startup.ordered.prepare import kid,pg


class Ordered(unittest.TestCase):
    def verify(self,*,keyword=None,path=None,fast=1,audit=1):
        pid=117
        k=dict(zip(K,(pid,fast,audit,91,4,4,65000,67,481,67 if audit else 2,0,67*fast,202)))
        p=dict(zip(P,(pid,fast,audit,1,fast,315*audit,0,20*fast,20*fast,284*fast,41*fast,315,142,3,0)))
        def line(name,values,changes):
            values.update(changes or {})
            return 'test '+name+' '+' '.join(map(str,values.values()))
        return counters(line('OrderK1',k,keyword),line('OrderP2',p,path),pid,fast,audit)

    def test_two_checks_and_normal(self):
        self.verify(fast=0)
        self.verify()
        self.verify(audit=0)

    def test_wrong_queries(self):
        for field,value in [('checked',66),('different',1),('used',68),('pid',3),('indexed',0)]:
            with self.subTest(field=field),self.assertRaises(Exception):
                self.verify(keyword={field:value})

    def test_wrong_path(self):
        for field,value in [('checked',0),('different',1),('skipped',19),('direct',0),('ordered',0)]:
            with self.subTest(field=field),self.assertRaises(Exception):
                self.verify(path={field:value})

    def test_transform_scope(self):
        k=kid()
        paths=pg()
        self.assertEqual(k['Order.h'],paths['Order.h'])
        self.assertEqual(k['OrderedMode.h'],paths['OrderedMode.h'])
        self.assertEqual(k['KeywordDependencies.h'].count(b'keywordName.contains(name)'),1)
        self.assertIn(b'searchBatch.match(searchIndex,name,original)',k['KeywordDependencies.h'])
        self.assertIn(b'uses.byPath().contains(counterpart)',paths['Plan.cpp'])
        self.assertIn(b'const bool single=ordered && family->basePaths.size()==1',paths['Plan.cpp'])
