import sys
from pathlib import Path
from unittest import TestCase
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'startup'/'spell'))
from make_zip import collapse,build


class PackTests(TestCase):
    source = ('filterByKeywords=example.esp|1:mgefsToAdd=example.esp|2~0~1~0\n'
              'filterByKeywords=example.esp|3:mgefsToAdd=example.esp|4~0~1~0\n'
              'filterByKeywords=example.esp|1:setFlags=noabsorb\n'
              'filterByKeywords=example.esp|3:setFlags=noabsorb\n'
              'filterByKeywords=example.esp|4:setFlags=noabsorb\n'
              'filterByKeywordsExcluded=example.esp|3:setFlags=noabsorb\n')

    def test_only_collapse_last_flags(self):
        expected=self.source.splitlines()[:2]+['','setFlags=noabsorb']
        self.assertEqual(collapse(self.source).decode('ascii').splitlines(),expected)
        for initial,changed in [('Excluded=example.esp|3','Excluded=example.esp|5'),
                                 ('noabsorb','instantcast'),('setFlags','removeFlags'),
                                 ('noabsorb','noabsorb:clear=true')]:
            with self.assertRaises(ValueError):
                collapse(self.source.replace(initial,changed))

    def test_unverified_release(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'test.zip'
            with self.assertRaises(ValueError):
                build(self.source.encode(),path)
            self.assertFalse(path.exists())

