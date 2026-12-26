import unittest

from startup.suite.harness import installed, oar_names


class PgRules(unittest.TestCase):
    def test_requires_same_full_combination(self):
        for mode in ("on", "audit"):
            with self.assertRaises(ValueError):
                installed.name_signature(mode, "both", False, True)
            with self.assertRaises(ValueError):
                oar_names.pg_options(mode, "rdf-full-audit", True)
            self.assertNotEqual(installed.name_signature(mode, "both", True, True),
                                installed.name_signature(mode, "both", True))
        with self.assertRaises(ValueError):
            oar_names.pg_options("off", "rdf-full", True)

    def test_data_thread_and_comparison(self):
        audit = ("[I] PG_RULES installed=1 audit=true tid=386\n"
                 "[I] PG_RULE_RESULT visits=8200 eligible=7900 used=0 checked=7900 "
                 "matched=50 different=0 passed=0 disable=0 sequence=31c8dcf05788fdc0\n")
        fast = audit.replace("true", "false").replace("used=0 checked=7900", "used=6823 checked=1077")
        verify = oar_names.pg_evidence
        self.assertEqual(verify("audit", audit, 386)["sequence"], verify("on", fast, 386)["sequence"])
        self.assertEqual(verify("on", fast, 386), verify("on", fast.replace("passed=0", "other=0"), 386))  # Up to core 1.2.3.11.
        for mode, log in (("audit", fast), ("on", audit), ("audit", audit * 2),
                          ("on", fast.replace("matched=50", "matched=310")),
                          ("on", fast.replace("6823", "6824").replace("1077", "1076")),
                          ("on", fast.replace("386", "378")), ("on", fast.replace("passed=0", "passed=1")),
                          ("on", fast.replace("different=0", "different=1")),
                          ("on", fast.replace("disable=0", "disable=1"))):
            with self.assertRaises(ValueError):
                verify(mode, log, 386)
