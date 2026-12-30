import json
from pathlib import Path
import re
import unittest
from startup.suite.compare_trials import distribution, snapshot, stages


class Stages(unittest.TestCase):
    log = ('[23:59:57.121] [1] [I] SUITE_INIT1 started\n'
           '[00:00:01.320] [1] [I] Schedule0\n'
           '[00:00:04.890] [2] [I] SUITE_DATA1\n'
           '[00:00:14.890] [1] [I] SUITE_MENU1\n')

    def test_midnight(self):
        self.assertEqual(stages(self.log), dict(init_input=4.199, input_data=3.57, data_menu=10))

    def test_invalid(self):
        for value in (self.log * 2, self.log.replace('Schedule0', ''),
                      self.log.replace('00:00:04', '00:00:00')):
            with self.assertRaises(ValueError):
                stages(value)


class Counts(unittest.TestCase):
    def test_dynamic_id_and_duplicates(self):
        def line(index):
            return f'[11:12:13:005] Item [0xFF{index:06X}] added to 10/20\n'
        self.assertEqual(distribution(line(2)), distribution(line(38)))
        threads = [distribution(line(2).replace('] ', f'] [{n}] [I] ', 1)) for n in (88724, 24124, '6668 ')]
        self.assertEqual(threads[0], threads[1])
        self.assertEqual(threads[0], threads[2])
        self.assertNotEqual(threads[0], distribution(line(2).replace('] ', '] [88724] [I] ', 1).replace('10/', '11/')))
        self.assertNotEqual(distribution(line(1)), distribution(line(2) + line(3)))

    def test_persistent_identity_and_counts(self):
        row = '[12:13:14:015] Foo [0xA~Example.esm] added to 1/5\n'
        for old, new in [('Foo', 'Bar'), ('1/5', '2/5'), ('1/5', '1/6'), ('0xA', '0xB'), ('esm', 'esp')]:
            self.assertNotEqual(distribution(row), distribution(row.replace(old, new)))

    def test_empty_is_inconclusive(self):
        with self.assertRaises(ValueError):
            distribution('[00:00] ...')


class World(unittest.TestCase):
    def test_compare_flags_and_equipment(self):
        def response(**values):
            return {'ok': True, 'data': values}
        state = dict(inventory=response(items=[dict(formId=1, count=1, equipped=False)]),
                     quests=response(quests=[dict(formId=2, editorId='quest', stage=5,
                                                active=True, completed=False)]),
                     papyrus_mcm=response(scripts=['Menu']), papyrus_ski=response(scripts=['UI']),
                     player=response(level=5), difficulty=response(level=2))
        before = snapshot(state)
        state['inventory']['data']['items'][0]['equipped'] = True
        state['quests']['data']['quests'][0]['active'] = False
        state['papyrus_mcm']['data']['scripts'][0] = 'menu'
        after = snapshot(state)
        self.assertEqual({k for k in before if before[k] != after[k]}, {'inventory', 'quests'})
        state['quests']['data']['truncated'] = True
        with self.assertRaises(ValueError):
            snapshot(state)


class TrialEvidence(unittest.TestCase):
    def test_packaged_build_has_full_audit_and_load_checks(self):
        folder = Path(__file__).resolve().parents[1] / 'verification/suitePhase2'
        report = json.loads((folder / 'phase2.json').read_text(encoding='utf-8-sig'))
        receipt = json.loads((folder / 'package.json').read_text(encoding='utf-8-sig'))
        entries = {e['path']: e['sha256'] for e in receipt['entries']}
        dll = entries['SKSE/Plugins/ActiveStartupSuite.dll']
        ini = entries['SKSE/Plugins/ActiveStartupSuite.ini']
        trials = [v for v in report.values() if v.get('dll_sha256') == dll]
        audits = [v for v in trials if 'KID_INDEX installed=true audit=true' in v['modules']]
        fast = [v for v in trials if v['ini_sha256'] == ini]
        self.assertTrue(audits)
        self.assertGreaterEqual(len(fast), 2)
        for run in audits + fast:
            self.assertEqual(run['warnings'], 0)
            self.assertIn('CNO_DONE skipped_waits=1 disable=0', run['modules'])
            done = next(m for m in run['modules'] if m.startswith('KID_DONE '))
            counts = {k: int(n) for k, n in re.findall(r'(\w+)=(\d+)', done)}
            self.assertGreater(counts['items'], 0)
            self.assertGreater(counts['candidates'], 0)
            self.assertLess(counts['candidates'], counts['total'])
            self.assertEqual(counts['fallback'], 0)
            self.assertEqual(counts['disable'], 0)
            if run in audits:
                self.assertEqual(counts['missed'], 0)
            else:
                self.assertIn('KID_INDEX installed=true audit=false', run['modules'])
                self.assertGreater(run['load'], 0)
                self.assertEqual(run['world_diff'], [])
