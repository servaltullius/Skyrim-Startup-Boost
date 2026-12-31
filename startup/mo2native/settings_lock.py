"""Add a lock of the settings to the generated completion-refresh sources of MO2 2.5.2.

python -m startup.mo2native.settings_lock <official src> <new folder>
"""
from pathlib import Path
import shutil
import sys

from startup.mo2native import refresh
from startup.mo2native.prepare import HASHES, once, original

HASHES.update({
    'settings.cpp': '1DE08B10439609C964CAE8B97205059B551DF2DCF1AE8D20CD346B4A9E589164',
    'settingsutilities.h': 'AF2CC844CF40B5C5BE48B29807FAFD3C2C90A37AE7BED7412145FF0758EA7142',
    'settingsutilities.cpp': 'D66F8C2A2BD460DD8B7EAA9BC18CD47C3D1451DCC50D670784DFFBF3FFBE4F3C',
})


def lock(src):
    """Let one thread at a time use the QSettings object of ModOrganizer.ini.

    MO2 2.5.2 shares it between threads. While it starts a program, the main thread walks the array of
    the executables. The refresh threads ask for archive_parsing_experimental at the same time, and
    half a second after the window appeared another thread asks which plugins are enabled. The array
    replaces the group name that the others copy. They then read another key, or the heap breaks
    (0xc0000374) and MO2 ends before the game starts. The official build has this as well.
    tests/test_mo2_settings_lock.py shows it with the functions of MO2.
    """
    held_here = '  const std::scoped_lock lock(settingsMutex());\n'
    header = original(src, 'settingsutilities.h')
    header = once(header, '#include <log.h>\n', '#include <log.h>\n#include <mutex>\n')
    header = once(header, 'class ExpanderWidget;\n}\n', '''class ExpanderWidget;
}

// For every use of the one QSettings object of MO2, for as long as its group or array is open.
// QSettings only allows different threads to use different objects.
std::recursive_mutex& settingsMutex();
''')
    for first in ('  const auto current = getOptional<T>(settings, section, key);\n',
                  '  if (settings.contains(settingName(section, key))) {\n'):
        header = once(header, first, held_here + first)
    held = '  const std::unique_lock<std::recursive_mutex> m_lock{settingsMutex()};\n'
    for rest in ('  QString m_name;\n', '  int m_count;\n', '  QString m_section;\n'):
        # The first member, so that it is locked before the group begins and unlocked after it ends.
        header = once(header, '  QSettings& m_settings;\n' + rest, held + '  QSettings& m_settings;\n' + rest)
    cpp = original(src, 'settingsutilities.cpp')
    cpp = once(cpp, 'bool shouldLogSetting(', '''std::recursive_mutex& settingsMutex()
{
  static std::recursive_mutex mutex;
  return mutex;
}

bool shouldLogSetting(''')
    first = '  if (key.isEmpty()) {\n    if (!settings.childGroups()'
    cpp = once(cpp, first, held_here + first)
    text = original(src, 'settings.cpp')
    for first in ('  m_Settings.sync();\n\n  const auto s = m_Settings.status();\n',
                  '  return m_Settings.status();\n',
                  '  QStringList v;\n\n  if (m_Settings.contains("mod_info_tabs")) {\n'):
        text = once(text, first, held_here + first)
    text = once(text, '  if (sync) {\n    m_Settings.sync();\n', '  if (sync) {\n  ' + held_here + '    m_Settings.sync();\n')
    return {'settings.cpp': text, 'settingsutilities.h': header, 'settingsutilities.cpp': cpp}


def sources(src):
    """The sources of the released build, and the lock."""
    return refresh.sources(src, always=True) | lock(src)


if __name__ == '__main__':
    src, dest = map(Path, sys.argv[1:3])
    changes = sources(src)
    shutil.copytree(src, dest)
    for name, text in changes.items():
        (dest/name).write_text(text, encoding='utf8')
