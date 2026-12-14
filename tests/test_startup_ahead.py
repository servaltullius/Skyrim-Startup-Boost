from pathlib import Path
from unittest import TestCase
from startup.ahead.verify import classify
from startup.catalog.verify import parse


class AheadEvidence(TestCase):
    def sample(self,**changes):
        row=dict(audit=0,first=0,second=0,nodes=2,nodes2=2,flags=0,
                 total=130,failed=2,hashes=30,bytes=9371,queries=129,hits=128,checks=2,
                 different=0,used=126,records=1200,compared=8)
        row.update(changes)
        return '[I] OARA1 '+' '.join(f'{k}={v}' for k,v in row.items())

    def test_validate(self):
        self.assertEqual(classify(self.sample(),2)['used'],126)
        self.assertFalse(classify(self.sample(audit=1,checks=128,compared=1200,used=0,flags=14),1)['fast'])
        self.assertFalse(classify('off',0)['fast'])

    def test_untrusted(self):
        for bad in [dict(used=127),dict(nodes2=3),dict(first=11),dict(flags=4),
                    dict(different=1),dict(hashes=0),dict(compared=0),dict(failed=9)]:
            with self.subTest(bad):
                with self.assertRaises((AssertionError,RuntimeError,ValueError)):
                    classify(self.sample(**bad),2)
        with self.assertRaises((AssertionError,RuntimeError,ValueError)):
            classify(self.sample(),0)

    def directory(self):
        body=[]
        for p in range(1,4):
            for c in range(4):
                body.append(f'STARTUPCAT1 1 2 {p} {c} 12 11 10 1 0 19 9 15 1 17 29')
        body.append('STARTUPCATEND1 1 2 1 0 512 20 20 400 0 0 25 532 2 3 0 0')
        return '\n'.join(body)

    def test_directory(self):
        report=parse(self.directory(),1,2)
        self.assertEqual(report['totals']['accepted'],120)
        for old,new in [('1 0 19','1 1 19'),('12 11 10','12 11 11'),('1 0 512','1 1 512'),
                        ('STARTUPCAT1','SKIPPED')]:
            with self.assertRaises((AssertionError,RuntimeError,ValueError)):
                parse(self.directory().replace(old,new,1),1,2)
