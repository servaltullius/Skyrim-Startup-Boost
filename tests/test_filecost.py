import unittest

from startup.filecost.prepare import insert
from startup.filecost.verify import parse,summarize

SAMPLE="""[I] CENPHASE 0 9 0
[I] CENPHASE 1 9 1000
[I] CENPHASE 2 9 1500000000
[I] CENPHASE 3 8 3500000000
[I] CEN1 12 9 100 4000000000 1137000
F 1 0 1 9 Listing Meshes Folder 2 90000 60000 1 1 30000 0
F 2 2 2 8 Create Top BSA 5 520000 130000 3 2 210000 0
F 2 1 2 8 Create Top BSA 1 50000 50000 1 0 0 0
F 3 3 3 7 WinAttributes Outside JSON 1 3000 3000 0 0 0 1
ENDCEN1 4
"""


class FileCost(unittest.TestCase):
    def test_partition(self):
        trace=parse(SAMPLE,12,8)
        self.assertEqual(trace['calls'],9)
        self.assertEqual(len(trace['timeline']),3)
        p=summarize(trace)
        self.assertEqual(p['main']['unclassified']['n'],2)
        self.assertEqual(p['other']['other']['n'],1)
        self.assertEqual(p['load']['all'],dict(n=6,ms=0.57))
        self.assertEqual(p['load']['missing'],dict(n=5,ms=0.52))

    def test_fail_on_unreliable_capture(self):
        for a,b in [('12 9 100','12 9 8'),('PHASE 2 9','PHASE 2 8'),('PHASE 3 8','PHASE 3 7'),
                    ('ENDCEN1 4','ENDCEN1 3'),('ENDCEN1 4',''),('F 2 2','F 2 0'),
                    ('F 2 1','F 2 2'),('F 1 0','F 8 0'),('F 3 3','F 3 4'),
                    (' 3 2 210000',' 3 1 210000'),('130000 3','10000 3'),
                    ('3000 0 0 0 1','3000 1 0 0 0')]:
            with self.subTest(fault=(a,b)), self.assertRaises(ValueError):
                parse(SAMPLE.replace(a,b),12,8)

    def test_body_is_evaluated_once(self):
        body='\n  if (skip) return fail();\n  return original();'
        s='DWORD WINAPI usvfs::hook_GetFileAttributesA(LPCSTR lpFileName)\n{'+body+'\n}\n'
        out=insert(s,'GetFileAttributesA','K::WinAttributes')
        self.assertEqual(out.count(body),1)
        self.assertEqual(out.count('meter.win('),1)
        self.assertIn('meter.ansi(lpFileName)',out)
        self.assertLess(out.index(body),out.index('meter.win('))
        self.assertIn('return value;',out)
        for change in (s+s,s.replace('fail()', '_ReturnAddress()')):
            with self.assertRaises(ValueError):
                insert(change,'GetFileAttributesA','K::WinAttributes')
