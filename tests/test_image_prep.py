import unittest

from startup.suite.harness import installed, oar_names


class Images(unittest.TestCase):
    def test_needs_full(self):
        for trial in ("audit", "on"):
            with self.assertRaises(ValueError):
                installed.name_signature(trial, "both", True, False, True)
            self.assertNotEqual(installed.name_signature(trial, "both", True, True, True),
                                installed.name_signature(trial, "both", True, True))
        with self.assertRaises(ValueError):
            oar_names.image_options("off", "rdf-full", True)

    def test_full_pixels_and_native_samples(self):
        original = "[I] PIXIMAGE1 1890 495516176 30 1860 0 0 0 12345\n"
        audit = ("[I] IMAGES installed=1 audit=true tid=121\n"
                 "[I] IMAGE_COUNTS part=icons native=0 eligible=1890 used=0 checked=1890 "
                 "different=0 pixels=495516176 sequence=1234123412341234\n"
                 "[I] IMAGE_COUNTS part=photos native=102 eligible=21 used=0 checked=21 "
                 "different=0 pixels=174182400 sequence=ffffaaaa11110000\n"
                 "[I] IMAGE_RESULT ready=1 other=0 disable=0\n" + original + "[I] PIXEND1 false 0\n")
        fast = (audit.replace("audit=true", "audit=false")
                .replace("used=0 checked=1890", "used=1829 checked=61")
                .replace("used=0 checked=21", "used=20 checked=1").replace("PIXIMAGE1 1890", "PIXIMAGE1 61"))
        verify = oar_names.image_evidence
        self.assertEqual(verify("audit", audit, 121, original)["icons"]["pixels"],
                         verify("on", fast, 121, original)["icons"]["pixels"])
        layout = "[I] ActiveStartupSuite v1-2-2-15\n[I] PHOTO_LAYOUTS count=2\n"
        mixed = fast.replace("used=20 checked=1", "used=19 checked=2").replace("174182400", "167961600")
        self.assertEqual(2, verify("on", layout + mixed, 121, original)["photos"]["layouts"])
        with self.assertRaises(ValueError):
            verify("on", layout + fast, 121, original)
        with self.assertRaises(ValueError):
            verify("on", layout + mixed.replace("167961600", "174182401"), 121, original)
        for mode, log in (("audit", fast), ("on", audit), ("on", fast.replace("ready=1", "ready=0")),
                          ("on", fast.replace("eligible=21", "eligible=20")),
                          ("on", fast.replace("native=0", "native=1")),
                          ("on", fast.replace("PIXIMAGE1 61", "PIXIMAGE1 60")),
                          ("on", fast.replace("tid=121", "tid=412")),
                          ("on", fast.replace("1829 checked=61", "1830 checked=60")),
                          ("on", fast.replace("different=0", "different=1")),
                          ("on", fast.replace("disable=0", "disable=1"))):
            with self.assertRaises(ValueError):
                verify(mode, log, 121, original)
