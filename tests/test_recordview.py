import unittest
import json
from copy import deepcopy
from startup.recordview.probe import BASE,REPORT,analyze,validate


class RecordView(unittest.TestCase):
    def setUp(self):
        self.base=json.loads(BASE.read_bytes())
        self.runs=[json.loads((REPORT/f"pass{i:02d}.json").read_bytes()) for i in range(1,4)]

    def test_report_recovers_two_separate_hashes_and_complete_chains(self):
        result=analyze(self.runs,self.base)
        self.assertEqual(result,json.loads((REPORT.parent/'summary.json').read_bytes()))
        self.assertNotEqual(result['digest'], result['source_sha256'])
        self.assertEqual(result['pairs'],30)
        self.assertGreater(result['chainMembers'],result['repeatedKeys'])

    def test_missing_pairs_or_changed_payload(self):
        with self.assertRaises(ValueError):analyze(self.runs[:2],self.base)
        for key,value in [('digest','0'*64),('verified',1),('samples',0),
                          ('source_sha256','1'*64),('chainMembers',0)]:
            runs=deepcopy(self.runs)
            runs[-1][key]=value
            with self.subTest(field=key),self.assertRaises(ValueError):analyze(runs,self.base)

    def test_broken_timings(self):
        for case in ('nonfinite','length','negative'):
            rec=deepcopy(self.runs[0])
            if case=='nonfinite':rec['timing'][1]['shaMs']=float('inf')
            if case=='length':rec['timing'].pop()
            if case=='negative':rec['timing'][0]['flatMs']=-1
            with self.subTest(case=case),self.assertRaises(ValueError):validate(rec,self.base)
