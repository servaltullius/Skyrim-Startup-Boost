import unittest

from startup.kid.compare_queries import queries, world_matches
from startup.kid.compare_port import paired, reference_id


class QueryTests(unittest.TestCase):
    def test_comparison_and_teardown(self):
        audit = ('] QUERY_START installed=true\n'
                 '] QUERY_RESULT audit=true failed=false queries=320 total=8000 candidates=1000 '
                 'checks=320 different=0 roots=130 visits=900 hits=220 verified=220 '
                 'lookup_us=230 reference_us=900 deps_us=78\n] QUERY_END disable=0\n')
        fast = (audit.replace('audit=true', 'audit=false').replace('checks=320', 'checks=131')
                .replace('verified=220', 'verified=119'))
        self.assertEqual(queries(audit, 'audit')['queries'], 320)
        self.assertEqual(queries(fast, 'fast')['checks'], 131)
        self.assertIsNone(queries('', 'control'))
        for old, new in [('failed=false', 'failed=true'), ('different=0', 'different=1'),
                         ('verified=220', 'verified=219'), ('checks=320', 'checks=101'),
                         ('disable=0', 'disable=1'), ('installed=true', 'installed=false')]:
            with self.assertRaises(ValueError):
                queries(audit.replace(old, new), 'audit')
        with self.assertRaises(ValueError):
            queries(fast, 'control')
        with self.assertRaises(ValueError):
            queries(fast + fast, 'fast')

    def test_paired_only_counts_same_binary_trials(self):
        fields = ('load', 'listener_s', 'dispatch_s', 'other_s', 'kid_lookup', 'kid')
        rows = {name: dict(menu=t, **dict.fromkeys(fields, 1)) for name, t in
                [('Audit', 105), ('Off1', 82), ('On1', 78), ('On2', 83), ('Off2', 81)]}
        result = paired(rows)
        self.assertEqual([v['menu'] for v in result['off_minus_on_s']], [4, -2])
        self.assertEqual(result['mean_s']['Off']['menu'], 81.5)
        self.assertEqual(result['mean_s']['On']['menu'], 80.5)
        del rows['On2']
        with self.assertRaises(KeyError):
            paired(rows)

    def test_reference_does_not_mix_counts_and_index(self):
        refs = [({'HighHeel': 499}, {'accepted': 853169}), ({'HighHeel': 503}, {'accepted': 853173})]
        self.assertEqual(reference_id(refs, *refs[1]), 2)
        with self.assertRaises(ValueError):
            reference_id(refs, refs[1][0], refs[0][1])
        with self.assertRaises(ValueError):
            reference_id(refs, dict(refs[0][0], other=1), refs[0][1])

    def test_world_drift_fails_even_when_queries_match(self):
        self.assertTrue(world_matches(dict(world_diff=[], oar_diffs={})))
        self.assertFalse(world_matches(dict(world_diff=['player'], oar_diffs={})))
        self.assertFalse(world_matches(dict(world_diff=[], oar_diffs={'projects': [0, 1]})))
        self.assertFalse(world_matches(dict(world_diff=None, oar_diffs=None)))
