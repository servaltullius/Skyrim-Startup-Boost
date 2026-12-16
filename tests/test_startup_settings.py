import copy
import hashlib
import struct
import unittest

from startup.kid.compare_order import recover_id
from startup.suite.check_settings import MCM, GROUPS, actor_nodes, compare_values, cosave, cosave_delta
from startup.suite.compare_nexus import verify_ordered_index


class SettingsTests(unittest.TestCase):
    def test_resolve_single_candidate(self):
        self.assertEqual(recover_id(1785923269941995008 - 17623115329721217689), "1B0088CA")
        with self.assertRaises(ValueError):
            recover_id(0)

    def test_exact_ordered_build(self):
        index = dict(
            items=91436,
            total=271716103,
            candidates=28405196,
            accepted=853173,
            missed=0,
            fallback=0,
            disable=0,
        )
        verify_ordered_index(index, 503)
        verify_ordered_index(dict(index, candidates=28405192, accepted=853169), 499)
        for k in index:
            with self.assertRaises(ValueError):
                verify_ordered_index(dict(index, **{k: index[k] + 1}), 503)
        with self.assertRaises(ValueError):
            verify_ordered_index(index, 499)

    def test_settings_reject_missing_and_distinguish_false_from_zero(self):
        before = dict(MCM)
        for key in GROUPS:
            before[key] = dict(count=1, keys=hashlib.sha256(key.encode()).hexdigest(), values={"a": "b"})
        after = copy.deepcopy(before)
        self.assertEqual(compare_values(before, after)["changed_values"], {})
        after["playerInt"]["values"]["a"] = "c"
        self.assertEqual(compare_values(before, after)["changed_values"], {"playerInt": 1})
        after["CalamityAffixes/bEnabled:General"] = 0
        with self.assertRaises(ValueError):
            compare_values(before, after)
        del after["playerFloat"]
        with self.assertRaises(ValueError):
            compare_values(before, after)

    def test_cosave_duplicated_chunks_and_corrupt_length(self):
        chunk = struct.pack("<3I", 7, 1, 3) + b"abc"

        def file(n):
            return b"SKSE" + struct.pack("<7I", 1, 2, 3, 1, 4, n, n * len(chunk)) + chunk * n

        raw = file(2)
        report = cosave_delta(raw, file(1))
        self.assertEqual(report["schema_delta"], {"00000004": [2, 1]})
        for bad in (raw[:-1], raw + b"x", raw.replace(b"SKSE", b"TEST")):
            with self.assertRaises(ValueError):
                cosave(bad)

    def test_transform_owner_and_list_framing(self):
        def record(tag, body):
            return struct.pack("<III", int.from_bytes(tag, "big"), 3, len(body)) + body

        def sample(n):
            name = b"HeelsFix.esp"
            data = b"".join(
                [
                    record(b"STTB", struct.pack("<IH", 1, len(name)) + name),
                    record(b"ACTM", struct.pack("<Q", 42)),
                    record(b"NOTM", bytes(4)),
                    record(b"NOEN", bytes(4)),
                    record(b"OVST", struct.pack("<I", n)),
                    record(b"OVRV", bytes(4)),
                    record(b"ACTM", bytes(8)),
                ]
            )
            return (
                b"SKSE"
                + struct.pack("<7I", 1, 2, 3, 1, int.from_bytes(b"SKEE", "big"), 7, len(data))
                + data
            )

        self.assertEqual(actor_nodes(sample(1)), {"0000002A/HeelsFix.esp": 3})
        for n in (0, 2):
            with self.assertRaises(ValueError):
                actor_nodes(sample(n))
