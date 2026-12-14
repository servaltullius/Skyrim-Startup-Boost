from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from startup.combo.verify_unified import measures, FAST
from startup.meta.verify import trace
from startup.combo.replication import combine


class CombinedStartupTests(unittest.TestCase):
    def test_do_not_merge_same_mo_pid_from_different_plugins(self):
        with TemporaryDirectory() as tmp:
            t=Path(tmp)
            d=t/'B1'
            d.mkdir()
            (d/'session.json').write_text('{"mo_pid": 5}',encoding='utf-8')
            for root,event in [(t,'request'),(t/'metadata','init')]:
                (root/'state').mkdir(parents=True)
                (root/'state/mo-5.jsonl').write_text(json.dumps(dict(pid=5,event=event)),encoding='utf-8')
            self.assertEqual(trace(d)[0]['event'],'request')
            self.assertEqual(trace(d,t/'metadata')[0]['event'],'init')

    def test_sensitivity_keeps_both_sides_or_neither(self):
        a=[55,52,51,53,49,54]
        b=[48,52,50,54,47,52]
        t=combine(a,b)
        self.assertEqual(t['pairs'],[-7,0,-1,1,-2,-2])
        self.assertEqual(t['wins'],4)
        s=combine(a,b,[0])
        self.assertEqual(s['base'],a[1:])
        self.assertEqual(s['unified'],b[1:])
        self.assertEqual(s['pairs'],t['pairs'][1:])
        self.assertEqual(s['wins'],3)
        self.assertAlmostEqual(s['mean_change'],-.8)
        with self.assertRaises(ValueError):combine(a,b[1:])

    def test_only_pair_verified_starts(self):
        rows=[dict(unified=dict(fast=f),seconds=defaultdict(float,mo_to_ready=t))
              for f,t in zip(FAST,(91,81,53,52,52,54,52,53))]
        with self.assertRaises(ValueError):measures(rows)
        with self.assertRaises(ValueError):measures(rows[2:-1])
        result=measures(rows[2:])['mo_to_ready']
        self.assertEqual(result['pairs'],[-1,-2,1])
        self.assertEqual(result['base_mean'],53)
        self.assertEqual(result['unified_median'],52)
        self.assertAlmostEqual(result['mean_change'],-2/3,places=5)
