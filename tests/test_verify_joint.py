import unittest
from collections import defaultdict
from startup.combo.verify_joint import measures


class JointSummary(unittest.TestCase):
    def test_pair_direction(self):
        def entry(f,t):
            return dict(joint=dict(fast=f),seconds=defaultdict(float,mo_to_ready=t))
        rows=[entry(0,60),entry(1,57),entry(1,56),entry(0,59),entry(0,57),entry(1,58)]
        result=measures(rows)['mo_to_ready']
        self.assertEqual(result['pairs'],[-3,-3,1])
        self.assertEqual(result['base_median'],59)
        self.assertEqual(result['joint_median'],57)
        self.assertAlmostEqual(result['mean_change'],-5/3,places=5)
        for changed in (rows[1:],rows[::-1],rows+[rows[-1]]):
            with self.assertRaises(ValueError):measures(changed)
