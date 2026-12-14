import unittest
from startup.inflate.verify import hint, validate, lifecycle


class TestResults(unittest.TestCase):
    def test_hint_size_and_order(self):
        rows=[f'[i] BlockBits1 {i} '+('02'*1024) for i in range(128)]
        self.assertEqual(hint('\n'.join(rows)),b'\x02'*131072)
        for invalid in (rows[:-1],rows[::-1],rows+[rows[0]],[f'[i] BlockBits1 {i} '+('00'*1024) for i in range(128)]):
            with self.assertRaises(ValueError):
                hint('\n'.join(invalid))

    def test_release_complete(self):
        x=dict(candidates=4097,checked=1100,reused=2997,changed=0,partial=1)
        e=dict(tests=5,failed=0,errors=0,pending=0,stale=0,normal=1099,unused=2997)
        lifecycle(x,e)
        for k in e:
            with self.assertRaises(ValueError):lifecycle(x,dict(e,**{k:e[k]+1}))
        with self.assertRaises(ValueError):lifecycle(dict(x,changed=1),e)

    def test_must_explain_rejected_blocks(self):
        x=dict(mode=2,armed=1,error=0,mismatch=0,calls=25,eligible=23,other=0,late=0,miss=2,
               candidates=21,checked=21,reused=0,bytes=10000,compared=10000,delivered=0,
               partial=0,changed=0,first_us=33,copy_ns=0)
        w=dict(files=2,bytes=40000,us=40,error=0,skipped=0,bad=1,limited=0,unique=20,duplicate=2,
               candidates=23,ignored=0,out=9800,slabs=1<<22,**{'in':5600})
        proof=dict(w,trailed=2,trailing_bytes=15,trailed_bytes=1500)
        first=dict(partial=2,eligible=23,bytes=11500)
        validate(x,w,2,proof,first)
        for p in (None,dict(proof,trailed=1),dict(proof,trailing_bytes=1),dict(proof,trailed_bytes=1700),
                  dict(proof,files=10),dict(proof,bad=0),dict(proof,unique=21)):
            with self.assertRaises(ValueError):validate(x,w,2,p,first)

    def test_replay_samples(self):
        x=dict(mode=3,armed=1,error=0,mismatch=0,calls=1146,eligible=1145,other=0,late=0,miss=1,
               candidates=1144,checked=1025,reused=119,bytes=1144000,compared=1025000,delivered=119000,
               partial=0,changed=0,first_us=33,copy_ns=5)
        w=dict(files=2,us=40,error=0,skipped=0,bad=0,limited=0,unique=7,duplicate=8,candidates=15,
               ignored=0,out=7000,slabs=1<<22,**{'in':3600})
        validate(x,w,3)
        for key,value in [('checked',1024),('armed',0),('mismatch',1),('changed',1),('partial',1),('mode',0),
                          ('delivered',10),('miss',0),('reused',0),('first_us',0),('copy_ns',0)]:
            with self.subTest(key=key),self.assertRaises(ValueError):validate(dict(x,**{key:value}),w,3)
        for key,value in [('slabs',40),('error',1),('candidates',13),('bad',1),('limited',1)]:
            with self.subTest(key=key),self.assertRaises(ValueError):validate(x,dict(w,**{key:value}),3)
        audit=dict(x,mode=2,checked=1144,reused=0,compared=1144000,delivered=0)
        validate(audit,w,2)
        with self.assertRaises(ValueError):validate(dict(x,mode=2),w,2)
