import unittest
from startup.resolve.verify import counters
from startup.combo.boost import mo_accel


class VerifyStartup(unittest.TestCase):
    audit="FORM1 480 true 26\nFORMEND1 400 2 390 390 0 10 0 0 0 0 false 621 199191\n"
    fast="FORM1 480 false 26\nFORMEND1 400 2 390 16 374 10 0 0 0 0 false 621 14123\nFORMSAVE1 false 374\n"
    mo=("Mo2PollYield active on ModOrganizer.exe 2.5.2 (test): 75 1ms-poll yields (preScan hit=102/miss=2, bg=30 ms)\n"
        "Mo2FastMeta (test): skipped=98, real=6, checks=4, MISMATCHES=0, noTweaksSet=123\n"
        "Mo2FastDirRefresh (test): hits=102, misses=2, checks=6, MISMATCHES=0\n")

    def test_resolver(self):
        self.assertEqual(counters(self.audit,480,621,"audit")["checked"],390)
        self.assertEqual(counters(self.fast,480,621,"fast",True)["fast"],374)
        self.assertEqual(counters("StartupForms idle: no mode",480,621,"off"),{"mode":"off"})

    def test_invalid_evidence(self):
        for s in (self.fast.replace("480","481"),self.fast.replace("621","641"),
                  self.fast.replace("0 0 0 0","0 1 0 0"),self.fast.replace("374 10","373 10"),
                  self.fast.replace("FORMSAVE1 false","FORMSAVE1 true"),self.fast*2):
            with self.subTest(s=s), self.assertRaises((ValueError,AssertionError,RuntimeError)):
                counters(s,480,621,"fast",True)

    def test_verification_cannot_use_fast_results(self):
        with self.assertRaises((ValueError,AssertionError,RuntimeError)):
            counters(self.fast.replace("480 false","480 true"),480,621,"audit",True)

    def test_mo2_coverage(self):
        self.assertEqual(mo_accel(self.mo)["dir"]["hits"],102)
        for s in (self.mo+self.mo,self.mo.replace("MISMATCHES=0","MISMATCHES=1"),self.mo.replace("checks=6","checks=0")):
            with self.assertRaises((ValueError,AssertionError,RuntimeError)):
                mo_accel(s)
