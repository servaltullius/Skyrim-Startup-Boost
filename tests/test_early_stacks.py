import gzip
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from startup.stacks.early import region,time,validate_launch


class StartupTrace(unittest.TestCase):
    def test_filter_observed(self):
        with TemporaryDirectory() as t:
            root=Path(t)
            stamp="2026-12-13T00:00:00+09:00"
            start=time(stamp)
            with gzip.open(root/'game.tsv.gz','wt',encoding='utf8') as out:
                out.write(json.dumps(dict(start=stamp,modules=['MOCK','engine','system'],pid=401))+'\n')
                out.write('50\t3\t8\t0:10 0:10 2:ff\n')
                out.write('150\t4\t1:af 0:20\n')
                out.write('1700000\t5\t0:10\n')
                out.write('2000000\t3\t1:8\n')
            intervals=[('startup',start-1,start+1),('post',start+1,start+2)]
            r=region(root,'game',401,intervals,3)
            self.assertEqual(r['startup']['unobserved'],1)
            self.assertAlmostEqual(r['startup']['until_first_sample'],1.00005,places=5)
            self.assertAlmostEqual(r['post-other']['after_last_sample'],0.3,places=5)
            self.assertEqual(r['startup']['samples'],1)
            self.assertEqual(r['startup']['cpu'],[(8,1)])
            self.assertEqual(dict(r['startup']['inclusive']),dict(mock=1,system=1))
            self.assertEqual(r['startup-other']['samples'],1)
            self.assertEqual(r['post-other']['samples'],1)
            self.assertNotIn('post',r)
            with self.assertRaises(ValueError):region(root,'game',400,intervals,3)

    def test_identity(self):
        with TemporaryDirectory() as t:
            root=Path(t)
            (root/'cpu.diagsession').write_bytes(b'example')
            def stamp(i):return '2026-12-13T00:00:%02d+09:00'%i
            s=dict(game_pid=70,mo_pid=50,mo=stamp(0),game=stamp(4))
            c=dict(complete=True,bytes=7,mo_pid=50,pid=70,mo=stamp(0),start=stamp(1),
                   began=stamp(3),stamp=stamp(4),added=stamp(7),end=stamp(16),flushed=stamp(17))
            (root/'session.json').write_text(json.dumps(s))
            meta=root/'collector.json'
            meta.write_text(json.dumps(c))
            self.assertEqual(validate_launch(root),s)
            for k,v in dict(complete=False,pid=71,mo_pid=48,began=stamp(5),stamp=stamp(8),bytes=1).items():
                with self.subTest(k=k),self.assertRaises(ValueError):
                    meta.write_text(json.dumps(dict(c,**{k:v})))
                    validate_launch(root)


if __name__=='__main__':
    unittest.main()
