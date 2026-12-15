import unittest

from startup.walkcache.compare_overlap import (
    Request, Record, search_summary, overlap, decode_summary, parse, SEARCH, DECODE,
)


def record(seed, route=0, **values):
    row = Record(60 if route else 20, 10000, 200, 5, route, 8, 100, 8, 100, 1, 0,
                 bytes([seed])*32, bytes([seed+1])*32)
    return row._replace(**values)


class TestOverlap(unittest.TestCase):
    live = dict(first=10, refs=40, modex=50, modex_ms=1, mx_start=55, mx_end=100)
    request = Request(1, 2, 0, 0, 4, 0, 0, 0, 2, 0, 300, 8, 5, 2, 0, 1)

    def test_later_duplicates_count_once(self):
        r = overlap([record(1)]*3, [record(1, 1)]*2 + [record(2, 1)]*3)
        self.assertEqual(r['engine_to_modex']['calls'], 2)
        self.assertEqual(r['modex_repeat']['calls'], 3)
        self.assertEqual(r['both']['calls'], 1)
        self.assertEqual((r['union_calls'], r['union_ms']), (4, .04))
        self.assertEqual(r['cold']['calls'], 1)

    def test_full_input_size_and_output(self):
        r = overlap([record(1)], [record(1, 1, size=9), record(1, 1, dst=bytes(32))])
        self.assertEqual(r['changed_outputs'], 1)
        self.assertEqual(r['engine_to_modex']['calls'], 1)
        self.assertEqual(r['modex_repeat']['calls'], 0)

    def test_residual_and_internal(self):
        r = decode_summary([record(3, consumed=5), record(3, 1, consumed=5), record(1, 2)], self.live, 5)
        self.assertEqual(r['engine_to_modex']['calls'], 1)
        self.assertEqual(r['whole']['engine_to_modex']['calls'], 0)
        self.assertEqual(r['internal']['calls'], 1)
        self.assertEqual(r['trailing_bytes']['engine'], {3: 1})

    def test_invalid_boundaries(self):
        for bad in (record(1, 1, utc=49), record(1, 1, tid=8), record(1, 1, status=0)):
            with self.assertRaises(ValueError):
                decode_summary([record(1), bad], self.live, 5)

    def test_raw_vs_canonical(self):
        a = self.request
        r = search_summary([a, a._replace(raw=3), a._replace(error=0)])
        self.assertEqual(r['groups']['all']['unique'], 2)
        self.assertEqual(r['groups']['all']['normalized'], 1)
        self.assertEqual(r['groups']['all']['repeats'], 1)
        self.assertEqual(r['changed_status'], 1)
        self.assertEqual(r['groups']['tree.outside']['calls'], 3)

    def test_exclude_late_search_and_invalid_sizes(self):
        a = self.request
        end = dict(files=2, calls=2, begin=1, walked=2, input=4, source=15, loader=5)
        raw = SEARCH.pack(*a)+SEARCH.pack(*a._replace(utc=10))+DECODE.pack(*record(1))+DECODE.pack(*record(1, 1))
        r = parse(raw, end, self.live)
        self.assertEqual(r['searches']['after_first'], 1)
        self.assertEqual(r['searches']['groups']['all']['calls'], 1)
        with self.assertRaises(ValueError):
            parse(raw[:-1], end, self.live)

