import unittest
from startup.schedule.verify_sets import validate


class Sets(unittest.TestCase):
    def test_disjoint_and_restored(self):
        p=dict(pid=32,first=9,second=6,before=(1<<12)-1)
        x=dict(pid=32,active=1,mask=65,other=p['before']-65,choice=6,cores=6,room=10,assigned=10,
               left=0,restored=1,expired=0,err=0,sibling=1,peer=11)
        validate(x,p,False,True)
        validate(dict(x,active=0,assigned=0),p,False,False)
        with self.assertRaises(ValueError):validate(x,p,True,True)
        for k,v in [('pid',1),('choice',1),('active',0),('mask',1),('other',p['before']),('cores',4),
                    ('assigned',0),('left',1),('restored',0),('expired',1),('err',1),('sibling',-1),('peer',0)]:
            with self.subTest(key=k),self.assertRaises(ValueError):validate(dict(x,**{k:v}),p,False,True)
