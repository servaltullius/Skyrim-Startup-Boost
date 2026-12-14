"""Pre-device replay must distinguish counters from path lookups."""
from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'/'trace'))
import pred3d as p

TRACE = """[log] PRED3D1\t50
MARK\tstart\t1\t10001\t41\t1\t40\t5\t6
MARK\tpost\t100\t10100\t41\t2\t50\t7\t8
MARK\tinput\t700\t10700\t41\t3\t50\t9\t9
LOOKUP\t1
VNAME\t1\t""" + '지역\\Test.ESP'.encode('utf-16-le').hex() + """
Q\t41\t1\t150\t360\t1
ENDD3D\t0
"""


class PreDevice(unittest.TestCase):
    def test_relative(self):
        origin,rows,_=p.decode(TRACE,50)
        self.assertEqual(origin,10000)
        self.assertEqual(rows[0][3],'지역/Test.ESP')
        self.assertEqual(p.classify(rows)['groups'],{'plugins':1})
        self.assertEqual(p.group('<outside-Data>'),'<outside-Data>')

    def test_invalid(self):
        for a,b in [('ENDD3D\t0','ENDD3D\t1'), ('10700','6000000'), ('\t360\t','\t701\t'),
                    ('LOOKUP\t1','LOOKUP\t2'),('ENDD3D\t0',''),('PRED3D1\t50','PRED3D1\t51')]:
            with self.subTest(key=a),self.assertRaises(ValueError):
                p.decode(TRACE.replace(a,b),50)

    def test_samples(self):
        t=datetime.now()
        rows=[dict(time=t+timedelta(milliseconds=i*100),reads=r,size=r,cpu=i,kernel=i,
                   other_count=30*i) for i,r in enumerate((3,3,4,4,4,17))]
        self.assertEqual(p.longest_flat(rows),(2,4))
        a=round(rows[2]['time'].timestamp()*p.NS)
        data=p.describe(rows,2,4,t,42,[(a,a+20,42,'a.bsa',1),(a+100,a+180,40,'b.ini',0)],0)
        self.assertEqual((data['reads'],data['other_count'],data['queries'],data['main_queries']),
                         (0,60,2,1))
        with self.assertRaises(ValueError):
            p.longest_flat(rows[::3])
        with self.assertRaises(ValueError):
            p.longest_flat([dict(rows[0],reads=5),rows[1]])

