import io
import struct
import unittest

from startup.bsaindex.census import HEADER, FILE, census
from startup.bsaindex.verify import parse, effect, MODES, TAGS, STAGES


def image(entries, flags=7, extra=b''):
    name = b'meshes\0'
    names = b''.join(('file%d.nif' % i).encode() + b'\0' for i in range(len(entries))) + extra
    header = HEADER.pack(b'BSA\0', 105, 36, flags, 1, len(entries), len(name), len(names), 1)
    folder = struct.pack('<QIIQ', 0, len(entries), 0, 0) + bytes([len(name)]) + name
    return header + folder + b''.join(FILE.pack(i, size, pos) for i, (size, pos) in enumerate(entries)) + names


class ArchiveLatencyTests(unittest.TestCase):
    def test_distinct_windows_and_read_pairs(self):
        from startup.bsaindex.latency import windows
        times = [1, 2, 5.25, 9.5, 14, 20]
        disk = [[t, {"drive": [n, n << 20]}, 0, [0, 0, 0, 3 << 20]] for n, t in enumerate(times)]
        rows = [dict(start=t, end=t + .12, latency_us=[[12, 250]] * 128) for t in times]
        sample = dict(input_seen=2, submit_seen=.5, windows=rows)
        rows[3]["latency_us"][:6] = [[125, 3]] * 6
        result = windows(sample, disk, "drive")
        self.assertEqual([r["slow"] for r in result], [0, 0, 0, 6, 0, 0])
        self.assertEqual(result[3]["repeat_slow"], 122)
        self.assertEqual(result[3]["disk_mib"], 3)
        for bad in [dict(latency_us=[[1, 0]] * 127), dict(latency_us=[[float("nan"), 0]] * 128),
                    dict(start=19), dict(end=21)]:
            with self.assertRaises(ValueError):
                windows({**sample, "windows": [*rows[:3], {**rows[3], **bad}, *rows[4:]]}, disk, "drive")
        with self.assertRaises(ValueError):
            windows(sample, disk[:-1], "drive")


class CensusTest(unittest.TestCase):
    def test_reads_only_names_not_payload(self):
        table = image([(12, 8191), (16, 8192), (0x40000001, 16384)], extra=b'ignored\0')
        fmt, stats, _ = census(io.BytesIO(table), 20000)
        self.assertEqual(fmt, '105/0x0007')
        self.assertEqual(stats['compressed'], 2)
        self.assertEqual(stats['payload_extra_pages'], 2)
        self.assertEqual(stats['archives_with_trailing_name_bytes'], 1)
        self.assertEqual(stats['table_bytes'], len(table))

    def test_inverted_and_embedded(self):
        table = image([(1, 1100), (0x40000005, 8192)], flags=259)
        _, stats, _ = census(io.BytesIO(table), 9000)
        self.assertEqual(stats['compressed'], 1)
        self.assertEqual(stats['embedded'], 2)
        self.assertEqual(stats['embedded_extra_pages'], 1)
        self.assertEqual(stats['compressed_only_extra_pages'], 0)

    def test_exact_compressed_pages_after_validation(self):
        pages = set()
        table = image([(10, 8191), (8, 8192), (0x40000006, 16384)])
        a = census(io.BytesIO(table), 20000)
        b = census(io.BytesIO(table), 20000, compressed_pages=pages)
        self.assertEqual(a, b)
        self.assertEqual(pages, {1, 2})
        pages.clear()
        census(io.BytesIO(image([(10, 8191)], flags=263)), 20000, compressed_pages=pages)
        with self.assertRaises(ValueError):
            census(io.BytesIO(image([(10, 8191), (24, 19999)])), 20000, compressed_pages=pages)
        self.assertFalse(pages)

    def test_bad_archive(self):
        table = image([(5, 1900)])
        for bad in [table[:16], table[:-2], table[:-1]+b'x', image([(5, 1998)]), image([(3, 800)]),
                    image([(5, 1000)], flags=71), table[:16]+b'\xff'*4+table[20:]]:
            with self.assertRaises(ValueError):
                census(io.BytesIO(bad), 2000)


class ReceiptTest(unittest.TestCase):
    log = """Archive directory enabled=true candidates=4 indexed=3 entries=12 native=1 ms=405
Archive directory reads before engine handover=2
File map of 10 files built in 1000 ms
Runtime environment ready in 3500 ms: mod manager 123 ms, file map 1001 ms
waited 2 ms for it
The main menu was held for 301 ms
"""
    oracle = dict(archives=4, indexed=3, indexed_files=12)

    def test_counts_and_times(self):
        self.assertEqual(parse(self.log, True, self.oracle)['reads'], 2)
        for key, value in [('enabled=true','enabled=false'), ('entries=12','entries=11'),
                           ('native=1','native=2'), ('405','1080'), ('1001','1009'),
                           ('handover','handed'), ('waited 2','waited 3020')]:
            with self.assertRaises(ValueError):
                parse(self.log.replace(key, value), True, self.oracle)
        with self.assertRaises(ValueError):
            parse(self.log * 2, True, self.oracle)

    def test_compare_pairs(self):
        metrics = ('archive_ms','map_ms','background_ms','environment_wait_ms','menu_hold_ms','reads')
        rows = [dict(label=tag, intervals=dict.fromkeys((*STAGES,'ready'), i),
                     archive=dict(enabled=mode, **dict.fromkeys(metrics, 12-int(mode))))
                for i,(tag,mode) in enumerate(zip(TAGS[2:], MODES[2:]))]
        m = effect(rows)
        self.assertEqual(m['archive_ms']['paired_delta'], [-1,-1,-1])
        self.assertEqual(m['ready']['paired_delta'], [1,-1,1])
        with self.assertRaises(ValueError):
            effect(rows[::-1])
