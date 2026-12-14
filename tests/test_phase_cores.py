import unittest
from startup.schedule.verify_phases import check_first,stats,ORDER


class CorePhases(unittest.TestCase):
    def test_reserved(self):
        old=dict(pid=555,choice=1,before=4095,fast=1)
        active=dict(pid=555,choice=1,cores=6,mask=130,other=3965,room=10,active=1,assigned=10,
                    err=0,expired=0,left=0,restored=1,sibling=200,peer=1200)
        self.assertEqual(check_first(active,old,1),active)
        for field,bad in [('pid',1),('other',4095),('choice',7),('expired',1),('restored',0),
                          ('left',10),('assigned',9),('active',0),('peer',0)]:
            with self.subTest(field=field):
                with self.assertRaises((AssertionError,ValueError,RuntimeError)):
                    check_first({**active,field:bad},old,1)

    def test_initial_audit(self):
        current=dict(pid=2,choice=2,before=4095,fast=0)
        info=dict(pid=2,choice=64,restored=1,active=0,err=0)
        self.assertEqual(check_first(info,current,0),info)
        for wrong in ({'err':3},{'assigned':3},{'expired':1},{'left':5}):
            with self.assertRaises((AssertionError,ValueError,RuntimeError)):
                check_first({**info,**wrong},current,0)
        with self.assertRaises((AssertionError,ValueError,RuntimeError)):
            check_first(info,current,1)

    def test_interleave(self):
        self.assertEqual(ORDER[2:],(0,1,1,0,0,1))
        with self.assertRaises((AssertionError,ValueError,RuntimeError)):stats([])
