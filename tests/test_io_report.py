"""Synthetic replay of stream, VFS and CPU boundaries."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest import TestCase, main

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'/'trace'))
import io_report as io

CAT = {'0000003C':dict(start_ms=8,ms=5)}
PATH = 'scripts/경로.pex'


def example():
    return ('[log] DETAIL1\n'
            'FIRST\t40\t8000000\t4\t9\t10\t12\t18\t1\t1\t16\t100\t0\n'
            'WORLD\t60\t9000000\t14000000\t5\t5\t5\t1\t100\t10\t20000\t5\t1\t901'
            '\t1\t2\t3\t4\t5\t1\t1\t0\t4\t3\n'
            'CHILD\t60\tCELL\t1\t2\t3000000\n'
            'READER\t17\nPATH\t1\t'+PATH.encode().hex()+'\n'
            'IO\tO\tL\t1\t999999\t1300000\t0\t0\t0\n'
            'IO\tR\tL\t1\t1300000\t1700000\t120\t115\t0\n'
            'READER\t30\nPATH\t1\t\n'
            'IO\tR\tC\t1\t3000000\t3700000\t100\t0\t3\n'
            'LOOKUP\t2\nVNAME\t1\t'+PATH.encode('utf-16-le').hex()+'\n'
            'Q\t12\t1\t1190000\t1290000\t1\n'
            'Q\t30\t1\t3010000\t3020000\t0\n'
            'DONE\t3\n[log] TRACE1\n')


class DetailTests(TestCase):
    def test_read_concentration(self):
        base = datetime(2026,1,1)
        data = [dict(time=base+timedelta(milliseconds=t),reads=n,size=b)
                for t,n,b in [(0,0,0),(100,5,5000),(110,45,5040),(120,85,5080),(400,100,7000)]]
        result=io.concentration(data,base,data[-1]['time'])
        self.assertEqual((result['burst_s'],result['burst_reads'],result['burst_bytes']),(.02,80,80))
        with self.assertRaises(ValueError):
            io.concentration(data[:3]+[data[1],data[-1]],base,data[-1]['time'])

    def decode(self, value):
        return io.decode(value,1000000,10000,CAT)

    def test_stream_boundaries(self):
        info,w,c,events,q = self.decode(example())
        self.assertEqual((info['input_to_first_reads'],info['input_to_first_bytes']),(6,88))
        self.assertEqual(info['after_shader_events'],2)
        self.assertEqual((events[0][2],events[1][2]),(PATH,'<unnamed>'))
        self.assertEqual(w['0000003C']['cpu_ms'],2)
        self.assertEqual(w['0000003C']['wall_ms'],5)
        self.assertEqual(w['0000003C']['child_ms'],3)
        self.assertEqual(len(c),1)
        summary = io.aggregate(events,lambda *args:'all')[0]
        self.assertEqual((summary['bytes'],summary['reads'],summary['errors']),(115,2,1))
        table = io.summarize_queries(q,lambda t,p:p)
        self.assertEqual(table,[dict(key=PATH,queries=2,hits=1,misses=1,sum_ms=.11,peak_ms=.1)])

    def test_stock(self):
        base = example().split('LOOKUP')[0]+'DONE\t3\n'
        info,_,_,_,q = self.decode(base)
        self.assertIsNone(info['lookup_rows'])
        self.assertFalse(q)

    def batched(self):
        return (example().replace('DETAIL1','DETAIL2')
                .replace('READER\t17','CELL\t60\t66\t1000000\t1\nCELL\t60\t67\t2000000\t0\nREADER\t17')
                .replace('1300000\t0\t0\t0\n','1300000\t0\t0\t0\t1\t300001\t300001\t0\n')
                .replace('120\t115\t0\n','120\t115\t0\t40\t200000\t15000\t39\n')
                .replace('100\t0\t3\n','100\t0\t3\t1\t700000\t700000\t0\n'))

    def test_batched_reads_and_cell_timing(self):
        data = self.batched()
        info,_,_,events,_ = self.decode(data)
        self.assertEqual((info['input_calls'],info['after_shader_calls']),(42,41))
        self.assertEqual(len(info['cells']),2)
        group = io.aggregate(events,lambda *_:'all')[0]
        self.assertEqual((group['sum_ms'],group['tiny'],group['reads']),(.9,39,41))
        for original,broken in [('1000000\t1','0\t0'),('200000\t15000','999999\t15000'),
                                ('40\t200000','0\t0')]:
            with self.subTest(original=original), self.assertRaises(ValueError):
                self.decode(data.replace(original,broken))

    def test_cell_breakdown(self):
        row = 'EXTRA\t60\t66\t1\t4\t235\t244\t1\t125000\n'
        data = self.batched().replace('READER\t17',row+
               'EXTRA\t60\t67\t2\t0\t244\t244\t0\t0\n'
               'DESC\t60\tREFR\t1\t1\t125000\nREADER\t17')
        info,worlds,_,_,_ = self.decode(data)
        c,other = info['cells']
        self.assertEqual([c['order'],other['order']],[1,2])
        self.assertEqual(c['cell_id'],'00000042')
        self.assertEqual((c['large_after']-c['large_before'],c['nested_ns']),(9,125000))
        self.assertEqual(info['descendants'][0]['type'],'REFR')
        self.assertEqual(worlds['0000003C']['child_ms'],3)
        for bad in (data.replace(row,''),data.replace(row,row.replace('66','67')),
                    data.replace('125000','1000001'), data.replace('125000','400',1),
                    data.replace('DESC\t60','DESC\t61')):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                self.decode(bad)

    def test_invalid(self):
        for initial,replacement in [('DONE\t3','DONE\t4'),('LOOKUP\t2','LOOKUP\t3'),
                                    ('Q\t12\t1','Q\t12\t2'),('WORLD\t60','WORLD\t5'),
                                    ('120\t115','120\t130'), ('CHILD\t60','CHILD\t9'),
                                    ('2\t3000000','2\t6000000'), ('\t901\t','\t1\t'),
                                    ('READER\t30','READER\t17'),('DETAIL1','X')]:
            with self.subTest(case=initial), self.assertRaises(ValueError):
                self.decode(example().replace(initial,replacement))


if __name__=='__main__':
    main()
