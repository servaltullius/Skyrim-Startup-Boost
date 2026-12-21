import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from startup.suite.options import package_full as full


class FullSetupTests(unittest.TestCase):
    def test_package_contract(self):
        self.assertNotIn(full.FULL, full.INPUTS)
        self.assertIn(full.CORE, full.INPUTS)
        self.assertEqual(len(full.INPUTS), 5)
        self.assertEqual(len(set(full.INPUTS.values())), 5)
        guide = (full.SOURCE / "Full.md").read_text(encoding="utf8")
        self.assertIn(full.EXE, guide)
        for file in full.CS:
            self.assertTrue((full.SOURCE / file).is_file(), file)
        for part in ("본체 되돌리기", "공용 파일 복구", "Shared", "Manual"):
            self.assertIn(part, guide)

    def test_core_substitution_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / full.CORE
            path.write_bytes(b"not the tested binary")
            with self.assertRaisesRegex(ValueError, "Core package drift"):
                full.pins(path)

    def test_generated_compatibility_table(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("SKSE/Plugins/ActiveStartupSuite.dll", b"dll")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / full.CORE
            path.write_bytes(data.getvalue())
            with patch.dict(full.INPUTS, {full.CORE: full.digest(data.getvalue())}):
                source = full.pins(path)
        for version in ("1.5.97", "1.6.1170", "1.7.104"):
            self.assertIn('"' + version + '"', source)
        self.assertNotIn('"1.6.640"', source)
        self.assertIn(full.digest(b"dll").upper(), source)
        self.assertIn(full.nexus.BUILDS[full.nexus.TEST7] + " " + full.nexus.TEST7_INI, source)
        for h in full.opts.release_trials().values():
            self.assertIn(h, source)
