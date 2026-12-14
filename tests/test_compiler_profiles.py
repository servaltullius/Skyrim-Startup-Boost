from pathlib import Path
from datetime import datetime,timezone,timedelta
import json
import hashlib
import os
import tempfile
import unittest
from unittest.mock import patch

from startup.compiler import record
from startup.compiler.target import source
from startup.compiler.verify import diff,selection


def put(p,v):
    p.write_text(json.dumps(v),encoding='utf8')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest().upper()


class ProfileChecks(unittest.TestCase):
    def setUp(self):
        box=tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        base=Path(box.name).resolve()
        self.trial=base/'DemoTrial'
        self.path=self.trial/'B1'
        self.path.mkdir(parents=True)
        self.build=base/'training'
        self.data=self.build/'counters'
        self.data.mkdir(parents=True)
        now=datetime.now(timezone.utc)
        put(self.path/'result.json',dict(timestamps=dict(game=(now-timedelta(seconds=59)).isoformat(),
                                                       menu=now.isoformat())))
        put(self.path/'session.json',dict(mo_pid=1,game_pid=2))
        put(self.path/'arrival.json',dict(pid=2))
        self.log=self.path/'ActiveStartup.log'
        self.log.write_text('TrainingRuntime1 pid=2 active=1\nTrainingMenu1 pid=2 calls=1 files=1 err=0')
        self.module=self.build/'Demo.dll'
        self.module.write_bytes(b'build')
        self.client=dict(baseline='C'*64,sha256=sha(self.module),file=str(self.module))
        self.clients={'Demo.dll':self.client}
        put(self.trial/'compiler.json',dict(mode='sample',clients=self.clients))
        put(self.trial/'before.json',dict(plugins={'Demo.dll':sha(self.module)}))
        self.sample=self.data/'Demo-Startup!1.pgc'
        self.sample.write_bytes(b'A'*160)
        self.exit=self.data/'Demo!1.pgc'
        self.exit.write_bytes(b'B'*160)
        self.result=self.data/'DemoTrial-B1'
        self.root=base

    def collect(self):
        with patch.object(record,'PRIVATE',self.root),patch.object(record,'check',return_value={'output':str(self.data)}):
            record.gather(self.build,self.trial,'B1')

    def test_menu_precedence(self):
        a,b=sha(self.sample),sha(self.exit)
        self.collect()
        r=json.loads((self.result/'samples.json').read_text('utf8'))
        self.assertEqual(r['samples']['Demo.dll']['sha256'],a)
        self.assertEqual(sha(self.result/self.exit.name),b)
        with self.assertRaises(ValueError):self.collect()

    def test_exit_only_rejected(self):
        self.sample.rename(self.build/self.sample.name)
        with self.assertRaises(ValueError):self.collect()
        self.assertTrue(self.exit.exists())

    def test_ambiguous_or_unclaimed(self):
        wrong=self.data/'Demo-Startup!2.pgc'
        wrong.write_bytes(b'Y'*160)
        with self.assertRaises(ValueError):self.collect()
        wrong.rename(self.data/'Other!1.pgc')
        with self.assertRaises(ValueError):self.collect()
        self.assertFalse(self.result.exists())

    def test_binary_identity(self):
        self.module.write_bytes(b'other data')
        with self.assertRaises(ValueError):self.collect()

    def test_pid_and_stamp(self):
        original=self.log.read_text()
        self.log.write_text(original.replace('Menu1 pid=2','Menu1 pid=3'))
        with self.assertRaises(ValueError):self.collect()
        self.log.write_text(original)
        os.utime(self.sample,(self.sample.stat().st_atime,self.sample.stat().st_mtime-14))
        with self.assertRaises(ValueError):self.collect()

    def test_selected_pair(self):
        run=self.trial/'compiler-B1'
        run.mkdir()
        p=self.trial/'compiler.json'
        put(p,dict(mode='optimized',clients=self.clients))
        held=run/'Demo.dll'
        held.write_bytes(b'original')
        self.client['baseline']=sha(held)
        put(p,dict(mode='optimized',clients=self.clients))
        put(self.trial/'before.json',dict(plugins={'Demo.dll':sha(held)}))
        row=dict(plan=sha(p),tag='B1',selection='optimized',previous='baseline',modules={'Demo.dll':sha(self.module)})
        put(run/'selection.json',row)
        self.assertEqual(selection(self.trial,1)['fast'],1)
        held.write_bytes(b'X')
        with self.assertRaises((ValueError,RuntimeError,AssertionError)):selection(self.trial,1)

    def test_pairs(self):
        d=diff([5,7,4],[3,5,5])
        self.assertEqual(d['pairs'],[-2,-2,1])
        self.assertEqual(d['mean_change'],-1)
        self.assertEqual(d['optimized_median'],5)

    def test_target_is_literal(self):
        o=dict(game='G:\\Game',library='C:\\Kit\\rt.dll',sha256='AB'*32,output='G:\\Profile')
        self.assertIn('0xab,0xab',source(o))
        o['output']='x"\ny'
        with self.assertRaises(ValueError):source(o)

if __name__=='__main__':unittest.main()
