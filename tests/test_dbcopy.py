import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from startup.dbcopy.measure import reports, profile, inventory, SIGNATURE


class ReadOnlyTable(unittest.TestCase):
    def observations(self):
        body = ["verified=20", "pair,mode,load_ms,queries_ms,total_ms"]
        for k in range(12):
            mode = "value" if k % 4 in (0, 3) else "const_ref"
            body.append(f"{k // 2 + 1},{mode},1,{3 if mode == 'value' else 0.5},5")
        return "\n".join(body)

    def test_crossed_pairs(self):
        doc = reports(self.observations())
        self.assertEqual(doc["effect"]["queries_ms"]["paired_mean"], -2.5)
        self.assertEqual(doc["effect"]["total_ms"]["paired_mean"], 0)
        self.assertEqual(doc["pairs"], 6)

    def test_missing_contaminated_measurement(self):
        body = self.observations()
        for changed in (
            body.rsplit("\n", 1)[0],
            body.replace("value", "const_ref", 1),
            body.replace("1,3,5", "1,nan,5", 1),
            body.replace("1,3,5", "1,3,2", 1),
        ):
            with self.assertRaises(ValueError):
                reports(changed)

    def test_first_caller_counts_only(self):
        sample = ["allocate"] * 4 + ["."] * 10 + ["allocate"] * 6 + ["free"] * 3 + ["allocate"] * 9
        doc = profile([(0, key, "") for key in sample])
        self.assertEqual(doc["allocation_groups_10_or_more"], [10])
        self.assertEqual(doc["heap"], {"allocate": 19, "free": 3})
        self.assertEqual(doc["samples"], 32)
        self.assertEqual(profile([])["samples"], 0)

    def test_only_matching_file_name_format(self):
        with TemporaryDirectory() as work:
            base = Path(work).resolve()
            folder = base / "p" / "SKSE" / "Plugins"
            folder.mkdir(parents=True)
            (folder / "a.dll").write_bytes(b"\x00" + SIGNATURE + b"\x00")
            (folder / "b.dll").write_bytes(b"versionlib-")
            result = inventory(base, {"a.dll": "p", "b.dll": "p", "test.dll": None})
            self.assertEqual(list(result["matching"]), ["a.dll"])
            self.assertEqual(result["unresolved"], 1)
            with self.assertRaises(ValueError):
                inventory(base, {"../x.dll": "p"})
