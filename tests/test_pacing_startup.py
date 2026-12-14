import unittest
from startup.pacing.verify import validate


class PacingEvidence(unittest.TestCase):
    def setUp(self):
        self.worker=dict(pid=22,main=4,tid=13)
        self.start=dict(pid=22,main=4,fast=1,timer=1,armed=1)
        self.end=dict(pid=22,main=4,fast=1,timer=1,armed=1,tid=26,calls=7100,sleeps=7100,
                      failed=0,other=0,slow=1,cpu=600000,wall=3130000)

    def test_measured(self):
        self.assertEqual(validate(self.start,self.end,self.worker)['sleeps'],7100)

    def test_unmodified(self):
        self.start.update(fast=0)
        self.end.update(fast=0,sleeps=0,slow=0)
        self.assertEqual(validate(self.start,self.end,self.worker)['sleeps'],0)

    def test_reject(self):
        for k,v in dict(pid=21,tid=13,main=3,timer=0,failed=1,armed=0,fast=0,
                        other=77,sleeps=7090,slow=8200,calls=0,wall=72000).items():
            with self.subTest(k=k), self.assertRaises(ValueError):
                validate(self.start,dict(self.end,**{k:v}),self.worker)


if __name__=='__main__':
    unittest.main()
