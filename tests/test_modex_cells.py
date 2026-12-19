import unittest

from startup.suite.harness import installed, oar_names


class ModexCells(unittest.TestCase):
    start = "[I] MODEX_CELLS installed=1 audit=true tid=123 indexed=4261 ms=2398\n"
    end = ("[I] MODEX_CELL_RESULT visits=4261 eligible=4200 used=0 checked=4200 records=195011 "
           "named=10122 different=0 other=0 disable=0 sequence=a055a044a033a022\n")

    def test_settings(self):
        for trial in ("rdf-full-audit", "installed"):
            with self.assertRaises(ValueError):
                oar_names.cell_options("audit", trial)
        for mode in ("off", None):
            with self.assertRaises(ValueError):
                installed.name_signature(mode, "both", True)
        for mode in ("audit", "on"):
            self.assertNotEqual(installed.name_signature(mode, "both", True),
                                installed.name_signature(mode, "both"))
        self.assertNotEqual(installed.name_signature("audit", "both", True),
                            installed.name_signature("on", "both", True))

    def test_native_and_fast_checks(self):
        audit = self.start + self.end
        fast = audit.replace("true", "false").replace("used=0 checked=4200", "used=4134 checked=66")
        verify = oar_names.cell_evidence
        self.assertEqual(verify("audit", audit, 123)["sequence"], verify("on", fast, 123)["sequence"])
        for mode, log in (("audit", fast), ("on", audit), ("audit", self.end+self.start),
                          ("audit", audit+self.start), ("on", fast.replace("4200", "4201")),
                          ("on", fast.replace("4134", "4135").replace("checked=66", "checked=65")),
                          ("on", fast.replace("tid=123", "tid=321")),
                          ("on", fast.replace("different=0", "different=1")),
                          ("on", fast.replace("other=0", "other=1")),
                          ("on", fast.replace("disable=0", "disable=1"))):
            with self.assertRaises(ValueError):
                verify(mode, log, 123)
