import unittest
from startup.schedule.verify_handoff import validate


class Handoff(unittest.TestCase):
    def setUp(self):
        self.a=dict(pid=2,main=7,phase=2,err=0,before=63,restored=63,fast=1,choice=4,target=16,applied=16,
                    cpu=4,last=4,cycles=5,us=8)
        self.p=dict(pid=2,main=7,before=63,restored=63)

    def test_unmodified_and_scoped(self):
        self.assertEqual(validate(self.a,self.p)['applied'],16)
        self.assertEqual(validate(dict(self.a,fast=0,applied=63,cpu=1,last=0),self.p)['applied'],63)

    def test_unwound_before_loader(self):
        for attr,val in (('pid',3),('main',8),('phase',3),('err',1),('restored',7),('fast',0),
                         ('choice',64),('target',32),('applied',63),('cycles',0),('last',6)):
            with self.subTest(reason=attr), self.assertRaises(ValueError):
                validate(dict(self.a,**{attr:val}),self.p)
