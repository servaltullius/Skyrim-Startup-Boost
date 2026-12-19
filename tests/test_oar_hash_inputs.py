import unittest

from startup.oar.hash_inputs import candidates


class HashInputs(unittest.TestCase):
    def test_depth_priority_empty_and_hidden(self):
        path = "meshes/actor/OpenAnimationReplacer/pack/"
        dar = "meshes/actor/DynamicAnimationReplacer/_CustomConditions/"
        order = "+Top\n-Disabled\n+Below"
        rows = {"mods/Below/" + path + "1/a.hkx": (4, 100),
                "mods/Top/" + path + "1/a.HKX": (20, 101),
                "mods/Top/" + path + "1/variants/b.hkx": (8, 102),
                "overwrite/" + path + "1/variants/b.hkx": (0, 103),
                "mods/Top/" + dar + "wrong.hkx": (50, 104),
                "mods/Top/" + dar + "123/ok.hkx": (80, 105),
                "mods/Disabled/" + dar + "123/extra.hkx": (10, 106),
                "mods/Below/" + path + "1.mohidden/a.hkx": (41, 107)}
        paths, totals = candidates(order, rows)
        self.assertEqual([s[1] for s in paths], [80, 20])
        self.assertEqual([totals[k] for k in ("files", "empty", "shallow", "shadowed", "expected", "bytes")],
                         [2, 1, 1, 2, 3, 100])
        self.assertEqual((paths, totals), candidates(order, dict(reversed(rows.items()))))

    def test_invalid_or_ambiguous_sources(self):
        prefix = "mods/Top/meshes/OpenAnimationReplacer/m/s/"
        for order, values in [("+Top\n+TOP", {"a.hkx": (4, 0)}), ("+Top", {"a.hkx": (-1, 0)}),
                              ("+Top", {"../q.hkx": (7, 0)}),
                              ("+Top", {"a.hkx": (9, 0), "A.HKX": (7, 1)})]:
            with self.assertRaises(ValueError):
                candidates(order, {prefix+k: v for k, v in values.items()})
