"""A failing proof must exclude the whole trial."""
import unittest
from collections import defaultdict
from startup.recycle.verify import FIELDS,FAST,parse,effects


class RecycleTests(unittest.TestCase):
    def line(self,mode,/,**changes):
        s=dict.fromkeys(FIELDS,0)
        s.update(pid=133,tid=328,mode=mode,active=int(bool(mode)),us=802)
        if mode:
            s.update(requests=3200,eligible=3000,offered=3692,caught=2700,
                     possible=2600,reused=2600 if mode==2 else 0,
                     checked=2700 if mode==1 else 1026,rejected=0,unsized=121,
                     peak=4901,drained=100,released=100 if mode==2 else 0)
        s.update(changes)
        return '[10:10:12] StartupReuse1 pgData '+' '.join(map(str,s.values()))

    def test_baseline_audit_and_reuse(self):
        for m in (0,1,2):
            x=parse(self.line(m),133,328,m,'pgData')
            self.assertEqual(x['mode'],m)

    def test_counter_failures(self):
        for m,edits in [(2,dict(rejected=1)),(1,dict(checked=2699)),(1,dict(reused=1)),
                        (2,dict(pid=12)),(2,dict(tid=339)),(2,dict(mode=1)),(2,dict(us=0)),
                        (2,dict(released=99)),(2,dict(peak=512*1024+1)),(0,dict(unsized=1)),
                        (2,dict(active=0)),(2,dict(checked=3)),(2,dict(caught=2699))]:
            with self.assertRaises(ValueError):parse(self.line(m,**edits),133,328,m,'pgData')

    def test_duplicates_and_missing_labels(self):
        for x in [self.line(2)+'\n'+self.line(2),self.line(2)+' 18',self.line(2).replace('pgData','pgFace')]:
            with self.assertRaises(ValueError):parse(x,133,328,2,'pgData')

    def test_pairs(self):
        rows=[dict(pool=dict(fast=f),seconds=defaultdict(float,pool_total=t))
              for f,t in zip(FAST,[95,80,3,2,2,4,2,3])]
        self.assertEqual(effects(rows[2:])['pool_total']['pairs'],[-1,-2,1])
        with self.assertRaises(ValueError):effects(rows[1:])
        with self.assertRaises(ValueError):effects(rows[2:-1])
