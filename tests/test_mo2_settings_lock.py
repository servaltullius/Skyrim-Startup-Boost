from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from mo2_native import READY, SOURCE, VCVARS, body, run_native
from startup.mo2native import refresh, settings_lock

# What settingsutilities.cpp takes from the other parts of MO2.
PARTS = {
    "log.h": """#pragma once
#include <Windows.h>
#include <wincred.h>
#include <QtWidgets>
#include <memory>
#include <optional>
namespace MOBase::log {
template <class... Args> void debug(Args&&...) {}
template <class... Args> void warn(Args&&...) {}
template <class... Args> void error(Args&&...) {}
}
""",
    "utility.h": "#pragma once\ninline int formatSystemMessage(unsigned long) { return 0; }\n",
    "expanderwidget.h": "#pragma once\nnamespace MOBase { class ExpanderWidget { public: QAbstractButton* button() const { return nullptr; } }; }\n",
}


class SettingsLock(unittest.TestCase):
    @unittest.skipUnless(READY, "Official 2.5.2 sources not prepared")
    def test_only_adds_the_lock_to_the_released_build(self):
        base, built = refresh.sources(SOURCE, always=True), settings_lock.sources(SOURCE)
        self.assertEqual({k: built[k] for k in base}, base)
        self.assertEqual(built.keys() - base.keys(), {"settings.cpp", "settingsutilities.h", "settingsutilities.cpp"})
        for name, added in (("settings.cpp", 4), ("settingsutilities.h", 10), ("settingsutilities.cpp", 7)):
            before, after = (SOURCE / name).read_text(encoding="utf8").splitlines(), built[name].splitlines()
            rest = iter(after)
            # Every original line stays, in order.
            self.assertTrue(all(line in rest for line in before), name)
            self.assertEqual(len(after) - len(before), added, name)

    @unittest.skipUnless(READY, "Official 2.5.2 sources not prepared")
    def test_every_use_of_the_settings_is_locked(self):
        built = settings_lock.sources(SOURCE)
        text = built["settings.cpp"]
        self.assertEqual(len(re.findall(r"scoped_lock lock\(settingsMutex\(\)\);", text)), 4)
        # These functions use the object without the shared ones of settingsutilities.h. The name of the file never changes.
        direct = {}
        for function in re.split(r"\n(?=[A-Za-z][^\n]*\([^\n]*(?:\n [^\n]*)*\n\{\n)", text):
            if re.search(r"\bm_Settings\.(?!fileName\()\w+\(", function):
                direct[function[:function.index("(")].split()[-1]] = "settingsMutex()" in function or "ScopedGroup sg(" in function
        self.assertEqual(direct, dict.fromkeys(("Settings::sync", "Settings::iniStatus", "Settings::dump",
                                                "GeometrySettings::modInfoTabOrder", "PluginSettings::setPersistent"), True))

    def test_rejects_other_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("settings.cpp", "settingsutilities.h", "settingsutilities.cpp"):
                (Path(folder) / name).write_text("changed")
            with patch.object(refresh, "sources", return_value={}), self.assertRaisesRegex(ValueError, "official 2.5.2"):
                settings_lock.sources(Path(folder))

    @unittest.skipUnless(READY and VCVARS.is_file(), "Qt or the compiler is not here")
    def test_one_thread_at_a_time_uses_the_settings(self):
        """The official functions lose a key or the heap when two threads use them. With the lock they do not."""
        names = ("settingsutilities.h", "settingsutilities.cpp", "settings.cpp")
        for locked, texts in ((False, {n: settings_lock.original(SOURCE, n) for n in names}), (True, settings_lock.sources(SOURCE))):
            with tempfile.TemporaryDirectory() as folder:
                work = Path(folder)
                for name, text in PARTS.items() | {(n, texts[n]) for n in names[:2]}:
                    (work / name).write_text(text, encoding="utf8")
                (work / "Bodies.inc").write_text("\n".join(body(texts["settings.cpp"], s) for s in (
                    "bool Settings::archiveParsing() const\n", "QSettings::Status Settings::sync() const\n",
                    "std::vector<std::map<QString, QVariant>> Settings::executables() const\n",
                    "QVariant PluginSettings::persistent(", "void PluginSettings::setPersistent(")), encoding="utf8")
                shutil.copyfile(Path(settings_lock.__file__).with_name("TestSettings.cpp"), work / "TestSettings.cpp")
                # Without the lock the writer breaks only about every second run.
                for who in ("refresh", "diagnosis") + ("writer",) * locked:
                    with self.subTest(locked=locked, who=who):
                        ran = run_native(self, work, "TestSettings", who, "2")
                        if locked:
                            self.assertEqual((ran.returncode, ran.stdout.split()), (0, ["wrong", "answers", "0"]), ran.stderr)
                        else:  # A wrong answer, a corrupt heap or a bad address. Nothing else shows the race.
                            self.assertIn(ran.returncode & 0xFFFFFFFF, (3, 0xC0000374, 0xC0000005))


if __name__ == "__main__":
    unittest.main()
