import unittest
from startup.scratchio.verify import result


class Storage(unittest.TestCase):
    def test_modes(self):
        self.assertTrue(result('STARTUPSTORE1 7 2 93 47 1 0 92 2 5 0',7,2)['fast'])
        self.assertFalse(result('STARTUPSTORE1 7 1 93 47 93 0 0 2 5 0',7,1)['fast'])
        self.assertEqual(result('STARTUPSTORE1 7 0 0 0 0 0 0 0 0 0',7,0)['claims'],0)

    def test_unfinished_or_changed(self):
        valid=[7,2,93,47,1,0,92,2,5,0]
        for k,value in enumerate((8,0,96,94,0,1,0,94,94,1)):
            row=valid.copy()
            row[k]=value
            with self.subTest(k=k):
                with self.assertRaises(ValueError):result('STARTUPSTORE1 '+' '.join(map(str,row)),7,2)
