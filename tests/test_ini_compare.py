"""Regression checks for startup INI outcome validation."""
from pathlib import Path
import sys
from unittest import TestCase

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'/'trace'))
from ini_compare import parse, fingerprint, compare


def example(n=0):
    return ('[test] INI1\t7\t1\t1\n'
            f'FILE\tDemo.ini\t5\t5\t1\t0\t5\t4\t1\t0\t{n}\t42\t13000\nENDINI\t5\n')


class IniReplay(TestCase):
    def test_skip_only(self):
        a=parse(example(),7)
        b=parse(example(3),7)
        self.assertEqual(fingerprint(a),fingerprint(b))
        b[0]['us']=1
        self.assertEqual(fingerprint(a),fingerprint(b))
        b[0]['fingerprint']=45
        self.assertNotEqual(fingerprint(a),fingerprint(b))

    def test_invalid(self):
        for src in [example(5),example(2).replace('ini\t5','ini\t37'),example().split('END')[0],
                    example().replace('ENDINI\t5','ENDINI\t0'),example()+example()]:
            with self.assertRaises(ValueError):
                parse(src,7)
        with self.assertRaises(ValueError):
            parse(example(),17)

    def test_pairing(self):
        rows=[({'plugins':'abc'},dict(label=i,trace='ABBA'[i],fingerprint='all',
                skipped=n,data_s=v,post_to_d3d_s=5,mo_to_game_s=12,game_to_input_s=30,
                input_to_data_s=40,data_to_menu_s=45,mo_to_menu_s=127))
              for i,(n,v) in enumerate([(0,3),(4,1),(4,2),(0,3)])]
        stats=compare(rows)['seconds']['data_s']
        self.assertEqual(stats['pairs_saved'],[2,1])
        self.assertEqual(stats['saved'],1.5)
        with self.assertRaises(ValueError):
            compare([rows[0],rows[1],rows[1],rows[3]])
        rows[2][1]['fingerprint']='different'
        with self.assertRaises(ValueError):
            compare(rows)
        rows[2][1]['fingerprint']='all'
        rows[1][0]['plugins']='def'
        with self.assertRaises(ValueError):
            compare(rows)

