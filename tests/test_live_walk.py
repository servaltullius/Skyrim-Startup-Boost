import unittest

from startup.suite.harness import installed, oar_names, series


class LiveWalk(unittest.TestCase):
    def test_read_ahead_rechecks_unqueued_files_and_bytes(self):
        log = ("[00:00:01.000] [1] [I] Schedule0 pid=1\n"
               "[00:00:45.000] [1] [I] HKX_READ queued=2 done=2 bytes=67 ms=40 pending=0\n")
        loader = ("[23:59:59.550] [FullPrefetch] complete files=4\n"
                  "[00:00:22.341] [EsmBgPrefetch] SUMMARY at kDataLoaded: files 4, "
                  "3.21 MiB warmed in 0.571 s (budget 2048 MiB)\n")
        inputs = dict(files=2, bytes=67, count_matches=True)
        check = series.read_ahead
        self.assertEqual(check(log, loader, inputs)["opened"], 4)
        for bad in (dict(files=3), dict(bytes=68), dict(count_matches=False)):
            with self.assertRaises(ValueError):
                check(log, loader, inputs | bad)
        for token in ("done=2", "pending=0", "HKX_READ"):
            with self.assertRaises(ValueError):
                check(log.replace(token, token+"9"), loader, inputs)
        for bad in (loader.replace("files=4", "files=3"), loader.replace("23:59:59", "00:00:02"),
                    loader.replace("3.21", "2048.00"), "", loader+loader):
            with self.assertRaises(ValueError):
                check(log, bad, inputs)

    def test_settings(self):
        for mode in ("on", "audit"):
            sig = installed.name_signature(mode, "both", True, True, True, True, True)
            self.assertNotEqual(sig, installed.name_signature(mode, "both", True, True, True, True))
            with self.assertRaises(ValueError):
                installed.name_signature(mode, "both", True, True, True, False, True)
        with self.assertRaises(ValueError):
            oar_names.walk_options("off", "rdf-full", True)

    def test_folders(self):
        audit = ("[77] [I] SUITE_INIT1 pid=111\n"
                 "[77] [I] LIVE_WALK installed=1 audit=true tid=77\n"
                 "[77] [I] LIVE_WALK_RESULT roots=255 opens=19271 ends=19271 items=278427 files=220622 "
                 "used=0 checked=19271 parallel=9401 different=0 failed=0 restored=1 sequence=1d34123412341234\n"
                 "[77] [I] Schedule0 pid=111\n")
        fast = audit.replace("audit=true", "audit=false").replace("used=0 checked=19271", "used=19113 checked=158")
        check = oar_names.walk_evidence
        self.assertEqual(check("on", fast), check("audit", audit))
        self.assertEqual(check("on", fast), check("on", fast.replace("[77]", "[77   ]")))
        with self.assertRaises(ValueError):
            check("on", fast.replace("[77] [I] LIVE_WALK_RESULT", "[78 ] [I] LIVE_WALK_RESULT"))
        with self.assertRaises(ValueError):
            check("on", audit)
        for token in ("tid=77", "roots=255", "checked=158", "parallel=9401", "ends=19271",
                      "different=0", "restored=1", "failed=0", "Schedule0"):
            with self.assertRaises(ValueError):
                check("on", fast.replace(token, token + "9"))
