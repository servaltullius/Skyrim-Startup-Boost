"""The histogram is only valid for one observed game and zero skipped calls."""
import unittest
from startup.rootcheck.verify_names import exclusions,FIELDS


class NameProof(unittest.TestCase):
    def test_reject_counts(self):
        v=dict(pid=43,mode=1,used=0,foreign=3)
        counts=[0]*len(FIELDS)
        counts[FIELDS.index('directChild')]=3
        line='[VFS] STARTUPNAMES1 43 '+' '.join(map(str,counts))
        self.assertEqual(exclusions(line,v)['directChild'],3)
        for row in [line+'\n'+line,line.rstrip(' 0'),line+' 0',line.replace(' 3 ',' 4 '),'',line.replace('43','44')]:
            with self.assertRaises(ValueError):exclusions(row,v)
        for invalid in [dict(v,used=1),dict(v,mode=2),dict(v,mode=0),dict(v,foreign=6)]:
            with self.assertRaises(ValueError):exclusions(line,invalid)
