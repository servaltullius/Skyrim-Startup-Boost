import unittest
from startup.schedule.verify import validate


class WorkerEvidence(unittest.TestCase):
    def setUp(self):
        self.start=dict(pid=100,main=20,fast=1,armed=1,ranked=1)
        self.end=dict(pid=100,main=20,tid=50,fast=1,armed=1,rank=1,error=0,started=1,
                      done=1,timing=1,before=15,after=16,prior=8,choice=12,preferred=12,
                      user=2500000,kernel=450000,life=3100000,wall=3150000,cycles=44000000)

    def test_reference(self):
        self.start['fast']=0
        self.end.update(fast=0,after=15,preferred=8)
        self.assertEqual(validate(self.start,self.end,20,100,50)['fast'],0)

    def test_enabled(self):
        self.assertEqual(validate(self.start,self.end,20,100,50)['preferred'],12)

    def test_reject(self):
        for k,v in dict(pid=99,tid=49,main=21,done=0,error=1,armed=0,fast=0,
                        rank=0,after=15,preferred=8,choice=64,cycles=0,life=12000).items():
            with self.subTest(k=k), self.assertRaises(ValueError):
                validate(self.start,dict(self.end,**{k:v}),20,100,50)


if __name__=='__main__':
    unittest.main()
