"""Offline tests for the read-only spell snapshot."""
import sys
from pathlib import Path
from unittest import TestCase

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'/'trace'))
import spell_check as sc


class SpellTests(TestCase):
    source = ('[log] SPELL1\t2\n'
              '256\t2097152\t526,4278190081,\t451/0/2/20,12/1/2/0,\n'
              '765\t0\t\t\nENDSPELL\t2\n')
    log = '[12:40] \tCastingType [0xFF000001] added to 32/40\n'

    def test_keyword_identity(self):
        a=sc.parse_snapshot(self.source)
        b=sc.parse_snapshot(self.source.replace('526,4278190081,','4278190082,526,'))
        self.assertEqual(sc.difference(a,b)['keywords'],1)
        n=sc.normalize(a,self.log)
        m=sc.normalize(b,self.log.replace('FF000001','FF000002'))
        self.assertEqual(n,m)
        self.assertEqual(sc.digest(n),sc.digest(m))
        with self.assertRaises(ValueError):
            sc.normalize(b,self.log)
        with self.assertRaises(ValueError):
            sc.normalize(a,self.log+self.log.replace('CastingType','SecondName'))

    def test_flags_effects_and_duplicate_keys(self):
        orig=sc.parse_snapshot(self.source)
        for k,after in [('flags',self.source.replace('2097152','0')),
                        ('effects',self.source.replace('451/0/2/20','451/0/2/21')),
                        ('keywords',self.source.replace('526,','526,526,'))]:
            self.assertEqual(sc.difference(orig,sc.parse_snapshot(after))[k],1)

    def test_reject_incomplete(self):
        for before,after in [('ENDSPELL\t2','ENDSPELL\t1'),('765','256'),
                             ('451/0/2/20','451/0/2'),('526,4278190081,','526')]:
            with self.assertRaises(ValueError):
                sc.parse_snapshot(self.source.replace(before,after))
        with self.assertRaises(ValueError):
            sc.difference(sc.parse_snapshot(self.source),{})

    def test_classifies_only_numbered_variants_in_the_same_slot(self):
        inv=dict(spell_count=1,catalog={'0000000B':'NSV_X_1','0000000C':'NSV_X_2',
                                       '0000000D':'NSV_Y_1'},
                 sar=[{'type':'MagicEffect','id':'0000000E'}])

        def row(k,duration=1):
            return {1:(1,(),((k,0,0,duration),))}

        def check(new):
            return sc.variant_comparison(row(11),new,inv)

        self.assertEqual(check(row(12))['nsv_variant_slots'],{'NSV_X':1})
        self.assertEqual(check(row(12))['other_changed_spells'],0)
        for other in [row(13),row(14),row(12,2),{1:(1,(),())}]:
            self.assertEqual(check(other)['other_changed_spells'],1)
        self.assertEqual(check(row(14))['absorption_effect_changes'],1)

