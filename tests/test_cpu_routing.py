import gzip
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from startup.stacks.extract import collect
from startup.stacks.meter import read_topology
from startup.stacks.routing import routing
from startup.stacks.early import time


class CpuRouting(unittest.TestCase):
    @staticmethod
    def pack(core,logical,group=0):
        return struct.pack('<IIIHBB',16,0,5,group,logical,core)

    def test_topology(self):
        b=b''.join(self.pack(i%2,i) for i in (3,2,0,1))
        self.assertEqual(read_topology(b,4),[0,1,0,1])
        self.assertEqual(read_topology(b,3),[])
        self.assertEqual(read_topology(self.pack(0,0,1),1),[])
        self.assertEqual(read_topology(b+self.pack(0,0),4),[])
        with self.assertRaises(ValueError):read_topology(b[:-1],4)

    def test_profile_filter(self):
        rows=[b'I-Start, 50, game.exe ( 12 ), 0x100, 0x4ff, 0, 0, 0, game.exe\n',
              b'SampledProfile, 55, other.exe (12), 3, 0x105, 0, mock\n',
              b'SampledProfile, 56, game.exe (22), 3, 0x107, 1, mock\n',
              b'SampledProfile, 60, game.exe ( 12 ), 3, 0x123, 11, mock\n',
              b'Stack, 60, 3, mock, 0x191, mock\n']
        cpus=[]
        maps,log=collect(rows,12,'game.exe',cpus)
        self.assertEqual(cpus,[11])
        self.assertEqual(maps.frame(log[0][2]),(0,35))
        self.assertEqual(log[0][3],[0x191])
        self.assertEqual(collect(rows,12,'game.exe')[1],log)

    def test_cpu_siblings(self):
        with TemporaryDirectory() as dest:
            f=Path(dest)/'trace.gz'
            start='2026-01-01T01:00:00+00:00'
            begin=time(start)
            with gzip.open(f,'wt',encoding='utf-8') as out:
                out.write(json.dumps(dict(pid=2,start=start))+'\n')
                out.write('1000\t4\t3\t0:11\n10000\t6\t1\t0:16\n')
                out.write('200000\t4\t1\t0:12\n300000\t4\t0\t0:17\n')
            trace=[('launch',4,begin,begin+0.26)]
            records=[[begin,begin+0.1,[0,80,0,100]],
                     [begin+0.1,begin+0.4,[0,100,30,20]]]
            r=routing(f,trace,2,records,[0,1,0,1])['launch']
            self.assertEqual(r['siblings'],2)
            self.assertEqual(r['sibling_load'],50)
            self.assertEqual(r['high_sibling_percent'],50)
            self.assertEqual(routing(f,trace,2,records,[0,1,2,3])['launch']['siblings'],0)
            with self.assertRaises(ValueError):routing(f,trace,3,records,[0,1,0,1])
