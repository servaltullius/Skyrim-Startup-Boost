import unittest
from startup.pixels.verify import inspect


class VerifyPixels(unittest.TestCase):
    audit = """PIX1 512 338 true
PIXIMAGE1 18 10500 18 0 0 0 0 120000
PIXLINE1 1201 9900 1201 0 0 0 0 4399
PIXEND1 false 0
"""
    fast = """PIX1 512 338 false
PIXIMAGE1 18 10500 16 2 0 0 0 120
PIXLINE1 1201 9900 1025 176 0 0 0 40
PIXEND1 false 0
PIXSAVE1 false 2 176
"""

    def test_exact_and_sampled(self):
        self.assertEqual(inspect(self.audit,512,338,"audit")["image"]["compared"],18)
        self.assertEqual(inspect(self.fast,512,338,"fast",True)["line"]["calls"],1201)

    def test_wrong_thread_user_and_mismatch(self):
        for sample in (self.audit.replace("338","336"),self.audit+self.audit,
                       self.audit.replace("18 0 0 0 0 120000","17 1 0 0 0 120000"),
                       self.audit.replace("1201 0 0 0 0 4399","1201 0 0 1 0 4399"),
                       self.audit.replace("false 0","true 0")):
            with self.subTest(sample=sample), self.assertRaises((ValueError,RuntimeError,AssertionError)):
                inspect(sample,512,338,"audit")
