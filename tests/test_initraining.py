import unittest
from startup.trace.verify_ini import validate


class IniTraining(unittest.TestCase):
    def test_scoped(self):
        base=dict(calls=10,skipped=0,numeric=9,numeric_changes=2,us=34)
        profile=dict(base,prefix=30)
        data=dict(base,prefix=5,skipped=2)
        off=dict(pid=7,mode=0,profile=0,expanded=0,learned=0,candidates=0,checked=0,used=0,different=0)
        audit=dict(off,mode=1,profile=1,expanded=1,learned=4,candidates=3,checked=3)
        fast=dict(audit,mode=2,checked=0,used=3)
        self.assertEqual(validate([profile,data],off,0,7,2)['skipped'],2)
        self.assertEqual(validate([profile,data],audit,1,7,2)['fast'],0)
        live=[profile,dict(data,skipped=5)]
        self.assertEqual(validate(live,fast,2,7,2)['skipped'],5)
        for key,v in [('pid',5),('mode',1),('mode',3),('profile',0),('checked',1),('different',1),('used',2),('expanded',2)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                validate(live,dict(fast,**{key:v}),2,7,2)
        for bad in ([dict(profile,skipped=3),data],[profile,dict(data,skipped=5,numeric_changes=5)]):
            with self.assertRaises(ValueError):validate(bad,fast,2,7,2)
        with self.assertRaises(ValueError):validate(live,dict(fast,mode=1),1,7,2)
