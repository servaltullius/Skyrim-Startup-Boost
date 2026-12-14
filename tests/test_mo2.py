"""Local, read-only consistency checks for the MO2 timing evidence."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import statistics
import sys
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'startup'))
from mo2.compare import attached, check, json_file, analyze, DIR
from profile_start import analyze as parse_launch


class MO2Reports(unittest.TestCase):
    def test_replay(self):
        manifest = json_file(DIR/'inventory.json')
        data = json_file(DIR/'replay.json')
        self.assertEqual(manifest['manifest'], data['manifest'])
        self.assertEqual(data['edge_cases'], 8)
        self.assertEqual(len(data['runs']),16)
        self.assertEqual(len({r['sha256'] for r in data['runs']}),1)
        for item in data['summary']:
            subset = [r for r in data['runs'] if (item['parser'],item['mib'])==(r['parser'],r['mib'])]
            self.assertEqual(len(subset),4)
            self.assertEqual(statistics.median(r['build_ms'] for r in subset),item['build_ms'])
            for r in subset:
                self.assertEqual(r['growth'],6 if r['mib']==4 else 0)
                self.assertEqual(r['unique']*2-1,r['reported'])
                self.assertEqual(r['ops'],manifest['entries']['D']+manifest['entries']['F'])

    def test_attribution(self):
        logs = ('usvfs dll sample initialized in process 123\n'
                'attached to mod_organizer_instance_1 with 1 nodes, size 4,194,304 B\n'
                'usvfs dll sample initialized in process 456\n'
                'attached to mod_organizer_instance_2 with 321 nodes, size 8,388,608 B\n')
        self.assertEqual(attached(logs,456),(161,8388608))
        for log in [logs.replace('321','322'), logs+logs, logs.split('456')[0]]:
            with self.assertRaises(ValueError):
                attached(log,456)

    def test_archive(self):
        desc=json_file(DIR/'package.json')
        path=ROOT/'dist'/desc['archive']
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest().upper(),desc['sha256'])
        with ZipFile(path) as z:
            self.assertIsNone(z.testzip())
            dlls = [key for key in z.namelist() if key.endswith(('.dll','.exe'))]
            self.assertEqual(dlls,['manual/usvfs_x64.dll'])
            self.assertEqual(hashlib.sha256(z.read(dlls[0])).hexdigest().upper(),desc['x64'])
            self.assertIn('source/usvfs/src/shared/tree_container.h',z.namelist())
            self.assertIn('LICENSE',z.namelist())

    def test_old_phases(self):
        report = json_file(DIR/'prior-stages.json')
        self.assertEqual(report['n'],6)
        for row in report['runs']:
            launch = json_file(ROOT/'verification/startup'/(row['label']+'.json'))
            self.assertAlmostEqual(sum(row['phases'].values()),launch['seconds']['game_to_menu'],delta=.006)
            self.assertAlmostEqual(row['oar_total'],sum(t['total'] for t in row['oar'].values()))

    def test_local_launches(self):
        if not (DIR/'comparison.json').exists():
            self.skipTest('No game trial recorded')
        report = json_file(DIR/'comparison.json')
        labels = [r['label'] for r in report['trials']]
        refs = [json_file(ROOT/'verification/startup'/f'index{i}.json') for i in range(1,5)]
        runs = [json_file(DIR/(key+'.json')) for key in labels]
        arg = [refs,json_file(DIR/'package.json'),json_file(DIR/'inventory.json')]
        self.assertEqual(set(check(runs,*arg)),{'stock','tkl'})
        for key in ('usvfs_hash','kid','modlist','plugins_idle','profile'):
            bad=deepcopy(runs)
            bad[0]['session'][key]='invalid'
            with self.assertRaises(ValueError):
                check(bad,*arg)
        with self.assertRaises(ValueError):
            check(runs+[runs[0]],*arg)
        if not (ROOT/'.local/vfsTrial/process.csv').exists():
            self.skipTest('Private process log unavailable')
        for label, run in zip(labels,runs):
            self.assertEqual(parse_launch(ROOT/'.local/vfsTrial'/label),run)
        self.assertEqual(analyze(labels),report)


if __name__=='__main__':
    unittest.main()
