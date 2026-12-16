import unittest
from unittest.mock import patch

from startup.mo2native.hybrid_inputs import PERSONAL, VFS, disable_oar
from startup.mo2native.compare_hybrid import proof


class HybridTest(unittest.TestCase):
    def test_exact_sections_only(self):
        original = (b'[OarProjects]\r\nEnabled=1\r\n[OarBatch]\nEnabled=1\n'
                    b'[Other]\nEnabled=1\n')
        self.assertEqual(disable_oar(original), original.replace(b'Enabled=1',b'Enabled=0',2))
        for invalid in (original*2, original[1:], disable_oar(original)):
            with self.assertRaises(ValueError):
                disable_oar(invalid)
        self.assertEqual(len(PERSONAL-VFS),17)
        self.assertEqual(len(VFS),4)

    def test_warm_receipt_is_bound_to_prior_results(self):
        prior = dict(sequence='abcd',map='ab',age=0,scope='prior')
        text = ('] CellScan1 fast=1 opened=4262 used=4195 checked=67 errors=0 '
                'compared=1162 matches=1162 records=195011 sequence=abcd map=ab\n'
                '] CellProof1 pid=2 mode=2 full=0 matching=1 published=1 age=1 '
                'entries=4262 reuse=1 extra=1 changed=0 mismatch=0\n')
        with patch('startup.mo2native.compare_hybrid.parse_log',return_value=dict(prior,age=1)):
            self.assertEqual(proof(text,2,prior)['used'],4195)
            for bad in (None,dict(prior,scope='changed')):
                with self.assertRaises(ValueError):
                    proof(text,2,bad)
            for key in ('matches=1162','pid=2','checked=67','matching=1','mismatch=0'):
                with self.assertRaises(ValueError):
                    proof(text.replace(key,key+'1'),2,prior)
