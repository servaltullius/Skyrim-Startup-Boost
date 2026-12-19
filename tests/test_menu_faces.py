import unittest

from startup.suite.harness import installed, oar_names


class MenuFaces(unittest.TestCase):
    def test_settings(self):
        for mode in ("on", "audit"):
            sig = installed.name_signature(mode, "both", True, True, True, True)
            self.assertNotEqual(sig, installed.name_signature(mode, "both", True, True, True))
            with self.assertRaises(ValueError):
                installed.name_signature(mode, "both", True, True, False, True)
        with self.assertRaises(ValueError):
            oar_names.face_options("off", "rdf-full", True)

    def test_native_faces(self):
        audit = ("[77] [I] SUITE_INIT1 pid=111\n"
                 "[77] [I] MENU_FACES installed=1 audit=true tid=77\n"
                 "[77] [I] MENU_FACE_RESULT ready=1 visits=23 eligible=7 used=0 checked=7 "
                 "different=0 glyphs=49143 mask=127 sequence=1234123412341234 other=0 disable=0\n"
                 "[77] [I] Schedule0 pid=111\n")
        fast = audit.replace("audit=true", "audit=false").replace("used=0 checked=7", "used=6 checked=1")
        check = oar_names.face_evidence
        self.assertEqual(check("on", fast), check("audit", audit))
        with self.assertRaises(ValueError):
            check("on", audit)
        layout = "[I] ActiveStartupSuite v1-2-2-15\n[I] MENU_FACE_SOURCES repacked=2 waitMs=0\n"
        updated = fast.replace("used=6 checked=1", "used=5 checked=2")
        self.assertEqual(check("on", layout + updated), check("audit", layout + audit))
        with self.assertRaises(ValueError):
            check("on", layout + fast)
        for token in ("tid=77", "mask=127", "checked=1", "other=0", "disable=0",
                      "different=0", "ready=1", "used=6", "Schedule0"):
            with self.assertRaises(ValueError):
                check("on", fast.replace(token, token + "9"))
