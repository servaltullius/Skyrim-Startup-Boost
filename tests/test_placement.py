import unittest
from startup.schedule.verify_placement import validate


class PlacementGuards(unittest.TestCase):
    def fixture(self,active):
        start=dict(pid=910,main=11,armed=1,ranked=1,fast=int(active))
        end=dict(start,tid=44,rank=1,started=1,timing=1,done=1,error=0,before=15,after=15,
                 choice=3,cycles=600000,life=800000,wall=900000,user=450000,kernel=300000)
        p=dict(start,tid=44,err=0,workererr=0,first=5,second=3,before=255,workerbefore=255,
               restored=255,chosen=32,workertarget=8,during=32 if active else 255,
               duringworker=8 if active else 255,loadermask=8 if active else 255,cpu=5,
               last=5,loadercpu=3,cycles=10,us=6500000)
        return [start,end,p,11,44,910]

    def test_accept(self):
        for mode in (False,True):
            self.assertEqual(validate(*self.fixture(mode))['fast'],mode)

    def test_cpu_and_restoration(self):
        for part,key,value in [(2,'restored',254),(2,'workerbefore',7),(2,'first',2),
                     (2,'during',255),(2,'err',1),(2,'last',4),(2,'loadercpu',1),
                     (2,'loadermask',0),(2,'cpu',66),(2,'fast',0),(1,'done',0),
                     (1,'after',16),(0,'main',14),(1,'tid',11),(2,'pid',909)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                args=self.fixture(True)
                args[part][key]=value
                validate(*args)
