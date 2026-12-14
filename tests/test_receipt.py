import hashlib
import unittest
from startup.receipt.verify import parse_log


def record(body):
    return 'test] CellReceipt1 '+body+' '+hashlib.sha256(body.encode()).hexdigest()+'\n'


class TestReceipt(unittest.TestCase):
    key=hashlib.sha256(b'first launch').hexdigest()
    def body(self,suffix=''):
        return self.key+' 1 2147483648 18446744073709551615 1 '+self.key+suffix

    def reject(self,row):
        with self.assertRaises((AssertionError,RuntimeError,ValueError)):
            parse_log(row)

    def test_exact(self):
        cert=parse_log(record(self.body()))
        self.assertEqual((cert['age'],cert['large'],cert['scope']),(1,1,self.key))
        self.assertEqual((cert['sequence'],cert['map']),('0000000080000000','ffffffffffffffff'))

    def test_truncated_or_appended(self):
        src=record(self.body())
        self.reject(src[:-4])
        self.reject(src+src)
        self.reject(src.replace(' 1 ',' 2 ',1))

    def test_numerical_ranges(self):
        self.reject(record(self.body().replace(' 1 ',' 17 ',1)))
        self.reject(record(self.body().replace('18446744073709551615','18446744073709551616')))

    def test_sparse_boundaries(self):
        self.assertEqual(parse_log(record(self.body(' 128 '+self.key)))['large'],2)
        for q in (0,1,129):
            self.reject(record(self.body(' '+str(q)+' '+self.key)))
        self.reject(record(self.body(' 5 '+'0'*64)))
        self.reject(record(self.body(' 5 '+self.key+' 3 '+self.key)))
