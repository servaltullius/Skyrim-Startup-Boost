from unittest import TestCase
from startup.patterns.verify import match_audit
from startup.stacks.critical_sources import short_name


class EvidenceChecks(TestCase):
    def test_separate_audit_count_signature_and_mode(self):
        base=dict(audit=1,fast=0,items=32,checked=32,mismatch=0,native=24,reused=0,signature=270)
        candidate=dict(base,audit=0,fast=1,native=0,reused=24,checked=1)
        match_audit(candidate,base)
        match_audit(dict(candidate,native=2,reused=22),base)
        with self.assertRaises(ValueError):match_audit(candidate,candidate)
        for field,value in [('items',31),('signature',200),('native',0),('reused',2),('mismatch',1),
                            ('audit',0),('fast',1),('checked',31)]:
            with self.subTest(field=field):
                with self.assertRaises(ValueError):match_audit(candidate,dict(base,**{field:value}))

    def test_symbol_group_names(self):
        self.assertEqual(short_name('void core::File::Load(int a)'),'core::File::Load')
        self.assertEqual(short_name(''), 'unresolved')
        self.assertEqual(short_name('void List<Model>::Add()'),'List<>::Add')
