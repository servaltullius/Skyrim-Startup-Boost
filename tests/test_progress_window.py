import unittest
from startup.progress.verify import outcome
ROWS="""[info] FasterCellLookup v1-7-2-0 loading
[info] Settings: enable-patches=true, cell-queue-batch=false, find-cell-logging=false, cell-queue-logging=false, progress-window=true
[info] Patches: load-gates=on, lookup-gates=on, runtime=AE 1.6.1170
[info] Generator: 225 plugin(s) needing work across 47 worldspace(s), 7 already OFST-intact, 3 thread(s)
[warning] one
[info] Generator: done in 607 ms — files=225/225, generated=2, cache-hits=397, OFST-intact=7, plugin-OFST-replaced=1, empty-worlds=14, no-bounds=0, identity-failed=0, verify-mismatch=1, scan-failed=0
[warning] two
[info] Phase: post-kDataLoaded work took 608 ms
"""


class Window(unittest.TestCase):
    def test_only_ui(self):
        a=outcome(ROWS)
        b=outcome(ROWS.replace('window=true','window=false').replace('607','205').replace('608','206'))
        self.assertEqual((a['fast'],b['fast']),(0,1))
        self.assertEqual((a['post'],b['post']),(608,206))
        self.assertEqual(a['coverage'],b['coverage'])

    def test_reject_invalid_runs(self):
        for a,b in [('files=225','files=224'),('window=true','window=0'),('runtime=AE','runtime=SE'),
                    ('enable-patches=true','enable-patches=false'),('lookup-gates=on','lookup-gates=off'),
                    ('scan-failed=0','scan-failed=2'),('608 ms','123 ms'),('OFST-intact=7','OFST-intact=8'),
                    ('identity-failed=0','identity-failed=1'),('cache-hits=397','cache-hits=397, cache-hits=45'),
                    ('[warning] one','[error] one')]:
            with self.subTest(a=a):
                with self.assertRaises((ValueError,AssertionError,RuntimeError)):
                    outcome(ROWS.replace(a,b))
        with self.assertRaises((ValueError,AssertionError,RuntimeError)):
            outcome(ROWS+ROWS)

    def test_warnings_compared_independent_of_order(self):
        a=outcome(ROWS)['coverage']
        b=outcome(ROWS.replace('] one','] tmp').replace('] two','] one').replace('] tmp','] two'))['coverage']
        self.assertEqual(a,b)
        self.assertNotEqual(a,outcome(ROWS.replace('] two','] three'))['coverage'])
        self.assertNotEqual(a,outcome(ROWS.replace('397','399'))['coverage'])
