import io
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree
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
        for file in full.CS + full.ASSETS:
            self.assertTrue((full.SOURCE / file).is_file(), file)
        for part in ("Shared", "Manual"):
            self.assertIn(part, guide)

    def test_guide_names_what_the_window_shows(self):
        guide = (full.SOURCE / "Full.md").read_text(encoding="utf8")
        window = (full.SOURCE / "SetupWindow.cs").read_text(encoding="utf8")
        for name in ("게임 가속", "MO2 가속", "MO2 선택", "설치", "되돌리기", "기록 보기", "복사", "MO2 가속도 설치",
                     "Game boost", "MO2 boost", "Install", "Undo", "Show record", "Copy", "Install the MO2 boost too"):
            self.assertIn('"' + name + '"', window)
            self.assertIn(name, guide)
        results = (full.SOURCE / "RunResults.cs").read_text(encoding="utf8")
        for state in ("대상 없음", "미적용", "일부 적용", "비교만", "모드 미감지", "확인 불가", "확인 필요", "오류"):
            self.assertIn('T("' + state + '"', results)
            self.assertIn(state, guide)

    def test_window_layout_has_every_named_part(self):
        """A missing name only fails when the window opens, so check the pairs here."""
        window = (full.SOURCE / "SetupWindow.cs").read_text(encoding="utf8")
        layout = ElementTree.parse(full.SOURCE / "SetupWindow.xaml")
        names = [v for e in layout.iter() for k, v in e.attrib.items() if k.endswith("}Name")]
        asked = re.findall(r'Find\(out \w+,"(\w+)"\)|FindName\("(\w+)"\)', window)
        self.assertGreater(len(asked), 30)
        self.assertEqual({a or b for a, b in asked} - set(names), set())

    def test_core_and_helper_belong_together(self):
        """The mod folder and the recovery record are named after the core they belong to."""
        self.assertEqual(full.FULL, "Boost-Full-1.2.4.0-rc.18.zip")
        self.assertEqual(full.CORE, "Skyrim-Startup-Boost-SKSE-1.2.4.0-rc.17-MO2.zip")
        self.assertTrue({"RunResults.cs", "SetupScene.cs", "SetupWindow.cs"} <= set(full.CS))
        core = (full.SOURCE / "Setup.cs").read_text(encoding="utf8")
        for marker in ("SKSE 1.2.4.0 RC 17", "SkyrimStartupBoost-1240.restore", "SSB-RC17-1"):
            self.assertIn(marker, core)
        self.assertIn("Full 1.2.4.0 RC 18", (full.SOURCE / "Full.md").read_text(encoding="utf8"))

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
        rows = [json.loads("[" + r + "]") for r in re.findall(r"new string\[\]\{([^{}]*\.bin[^{}]*)\}", source)]
        self.assertEqual({r[0]: r[3::3] for r in rows}, {"1.5.97": ["2.0.20"], "1.6.1170": ["2.2.8", "2.2.6"], "1.7.104": ["2.3.1"]})
        for row in rows:
            self.assertTrue(all(re.fullmatch("[0-9A-F]{64}", h) for h in (row[2], *row[4::3], *row[5::3])), row)
        self.assertIn(full.digest(b"dll").upper(), source)
        for old in (full.nexus.TEST7, full.nexus.RC4, full.nexus.RC8, full.nexus.RC10, full.nexus.RC12, full.nexus.RC13):
            self.assertIn(full.nexus.BUILDS[old] + " " + full.nexus.TEST7_INI, source)
        sound = re.search(r"string\[\] Sound = (.*);", source)[1]
        for old in (full.nexus.RC14, full.nexus.RC15, full.nexus.RC16):
            pair = full.nexus.BUILDS[old] + " " + full.nexus.RC14_INI
            self.assertIn(pair, source)
            self.assertEqual(pair in sound, old != full.nexus.RC14)  # Undo warns about RC 14 and older ones.
        for h in full.opts.release_trials().values():
            self.assertIn(h, source)
        self.assertIn('Release = "1.2.4.0 RC 18"', source)
        trials = full.opts.release_trials()
        earlier, older = full.opts.load_earlier(trials)
        self.assertEqual(set(earlier["ModOrganizer.exe"]), set(full.OLDER_MO2))
        self.assertIn(f'{{"ModOrganizer.exe", new string[]{{"{earlier["ModOrganizer.exe"][0]}"}}}}', source)
        for original, program in {**full.opts.load_programs(), **full.opts.load_boosted(trials), **older}.items():
            self.assertIn(f'{{"{original}", "{program}"}}', source)
