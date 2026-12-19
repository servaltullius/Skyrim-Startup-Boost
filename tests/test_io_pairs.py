"""The two I/O diagnostics must remain isolated and finish before consumption."""
import unittest

from startup.suite.harness.io_pairs import compare, hkx_result


class DiagnosticPairs(unittest.TestCase):
    def setUp(self):
        self.counts = dict(files=2, bytes=9, signature="candidate-set")
        self.info = dict(mode="data", pid=4, exit="complete", start=1., end=3.,
                         identities="a"*64, completed=2, bytes=9, counts=self.counts)

    def result(self, **kwargs):
        return hkx_result({**self.info, **kwargs}, self.counts, 4, .5, 16000)

    def test_matching_open_and_read(self):
        a = self.result(mode="open", bytes=0)
        b = self.result()
        self.assertEqual(compare(a, b)["second"]["before_cache_s"], 13.5)
        self.assertEqual(compare(b, a)["second"]["elapsed_s"], 2)
        busy = compare(dict(a, cpu=[1., 2.1]), dict(b, cpu=[0., 0.]))
        self.assertFalse(busy["timing_controlled"] or busy["low_load"])
        low = compare(dict(b, cpu=[1., 2.]), dict(a, cpu=[0., 0.]))
        self.assertTrue(low["low_load"])
        self.assertEqual(low["order"], ["data", "open"])
        self.assertFalse(low["timing_controlled"])
        for key in ("identities", "signature"):
            with self.assertRaises(ValueError):
                compare(a, {**b, key: "b"*64})

    def test_refuse_partial_or_overlapping_read(self):
        for change in (dict(exit="timeout"), dict(completed=1), dict(end=16.1), dict(end=17.),
                       dict(start=0.), dict(bytes=8), dict(mode="open"), dict(pid=3), dict(counts={})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.result(**change)

    def test_only_one_variable(self):
        for a, b in (("default", "read"), ("read", "both"), ("default", "embedded")):
            self.assertEqual(compare(dict(mode=a), dict(mode=b))["first"]["mode"], a)
        for a, b in (("open", "read"), ("read", "read"), ("default", "both")):
            with self.assertRaises(ValueError):
                compare(dict(mode=a), dict(mode=b))
