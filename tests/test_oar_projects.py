import unittest
from pathlib import Path

from startup.oar.compare import counters, digest, groups, load, verify_pair


class OarComparison(unittest.TestCase):
    def test_game_trials_against_packaged_baseline(self):
        evidence = Path(__file__).resolve().parents[1] / 'verification'
        package = load(evidence / 'suitePhase2/package.json')
        entries = {f['path']: f['sha256'] for f in package['entries']}
        runs = load(evidence / 'suiteOar/trials.json')
        audit = runs['suiteOarInputAudit/B3']
        reference = runs['suiteOarRef1/B1']
        accelerated = runs['suiteOarInput1/B1']
        self.assertNotEqual(reference['dll_sha256'], accelerated['dll_sha256'])
        self.assertNotEqual(audit['ini_sha256'], accelerated['ini_sha256'])
        for i in (1, 2):
            control, fast = runs[f'suiteOarRef{i}/B1'], runs[f'suiteOarInput{i}/B1']
            for ext in ('dll', 'ini'):
                self.assertEqual(control[ext + '_sha256'], entries['SKSE/Plugins/ActiveStartupSuite.' + ext])
                self.assertEqual(fast[ext + '_sha256'], accelerated[ext + '_sha256'])
            self.assertFalse(control['oar_modules'])
            self.assertEqual(len(counters(fast['oar_modules'], 'OAR_INPUT')), 2)
            self.assertEqual(len(verify_pair(audit, fast)), 2)
            for trial in (control, fast):
                self.assertEqual(trial['oar_counts'], reference['oar_counts'])
                self.assertEqual(trial['oar_digests'], reference['oar_digests'])
                self.assertEqual(trial['oar_default_duplicates'], reference['oar_default_duplicates'])
                self.assertEqual(trial['oar_diffs'], {})
                self.assertEqual(trial['world_diff'], [])
                self.assertTrue(trial['counts'] and trial['form_cache'])
                self.assertGreater(trial['load'], 0)

    def test_count_starts_keep_multiplicity(self):
        rows = [
            '[10:00:00.002] [785  ] [I] Creating replacement animations for Actors/...',
            '[10:00:00.004] [71562] [I] Time spent creating replacement animations for Actors/:',
            '[10:00:00.005] [12345] [I] Creating replacement animations for Actors/...',
            '[10:00:00.011] [2    ] [E] Failed to parse file: example',
            '[10:00:00.013] [36   ] [W] warning',
        ]
        counts = groups('\n'.join(rows))
        self.assertEqual(counts['projects'].total(), 2)
        self.assertEqual(counts['errors'].total(), 1)
        self.assertEqual(counts['warnings'].total(), 1)
        self.assertEqual(counts, groups('\n'.join(reversed(rows))))
        self.assertNotEqual(digest(counts['projects']), digest(groups('\n'.join(rows[1:]))['projects']))

    def test_unreadable_lines_fail(self):
        with self.assertRaises(ValueError):
            groups('[10:00:00] broken')

    @staticmethod
    def run_data(audit):
        lines = [f'OAR_PROJECTS installed=true audit={str(audit).lower()}',
                 'OAR_RESULT names=301 lists=4 rows=7 paths=76 order=81',
                 'OAR_NAMES calls=12 new=8 existing=1 hashes=2 native=1 '
                 f'checked={9 if audit else 2} different=0',
                 'OAR_ORDER lists=4 updates=45 stationary=31 '
                 f'checked={31 if audit else 1} different=0 fallback=false',
                 'OAR_DONE disable=0']
        return dict(oar_modules=lines, dll_sha256='a', oar_default_duplicates={'DefaultMale': 2},
                    world_diff=[], oar_diffs={})

    def test_only_accept_full_same_build_comparison(self):
        verify_pair(self.run_data(True), self.run_data(False))
        for i, before, after in [(1, 'order=81', 'order=10'), (1, 'paths=76', 'paths=33'),
                                 (2, 'different=0', 'different=1'), (3, 'fallback=false', 'fallback=true'),
                                 (3, 'checked=31', 'checked=30'), (4, 'disable=0', 'disable=1')]:
            audit = self.run_data(True)
            audit['oar_modules'][i] = audit['oar_modules'][i].replace(before, after)
            with self.assertRaises(ValueError):
                verify_pair(audit, self.run_data(False))
        for name, value in [('dll_sha256', 'b'), ('oar_default_duplicates', {}), ('world_diff', None),
                            ('oar_diffs', {'errors': [0, 1]})]:
            with self.assertRaises(ValueError):
                verify_pair(self.run_data(True), dict(self.run_data(False), **{name: value}))

    def test_distinguish_input_order_from_missing_content(self):
        audit, fast = self.run_data(True), self.run_data(False)
        row = 'OAR_INPUT base=3 sequence=4 requests=7 members=9 verified=12'
        for run in (audit, fast):
            run['oar_modules'].append(row)
        fast['oar_modules'][1] = fast['oar_modules'][1].replace('order=81', 'order=82')
        with self.assertRaises(ValueError):
            verify_pair(audit, fast)
        changed = row.replace('sequence=4', 'sequence=5')
        fast['oar_modules'][-1] = changed
        self.assertEqual(verify_pair(audit, fast), [dict(input_order_equal=False,
                         path_order_equal=True, list_order_equal=False)])
        for key in ('base', 'requests', 'members', 'verified'):
            fast['oar_modules'][-1] = changed.replace(key + '=', key + '=1')
            with self.assertRaises(ValueError):
                verify_pair(audit, fast)
