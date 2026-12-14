import unittest
from startup.schedule.verify_early import validate


class InitPlacementGuard(unittest.TestCase):
    def test_identity_and_epoch(self):
        p=dict(pid=47,main=16,before=255,restored=255)
        x=dict(pid=47,tid=16,fast=1,ranked=1,err=0,start=3,end=3,choice=3,before=255,
               during=8,restored=255,priority=16,lastpriority=16,stage=1,init=16000,
               us=4600000,cycles=500000,kernel=50000,user=150000)
        self.assertEqual(validate(x,p),x)
        self.assertFalse(validate(dict(x,fast=0,during=255,start=7,end=2),p)['fast'])
        for k,v in [('pid',14),('tid',1),('err',5),('ranked',0),('start',4),('end',1),
                    ('lastpriority',17),('stage',0),('before',15),('during',255),('restored',254),
                    ('choice',64),('init',0),('us',1),('cycles',0),('user',6000000)]:
            with self.subTest(field=k),self.assertRaises(ValueError):
                validate(dict(x,**{k:v}),p)
        with self.assertRaises(ValueError):
            validate(x,dict(p,before=127))
