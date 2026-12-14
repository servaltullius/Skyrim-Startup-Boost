"""Materialize only the translated source files in a separate build tree."""
from pathlib import Path
import argparse
import re
if __package__:
    from .generate import BASE, HASHES, once, original, render, write
else:
    from generate import BASE, HASHES, once, original, render, write

HASHES.update({
    'envfs.h': '36EEC1A04D0CDDB984A44760AC368C0A3C8962DCCE0F27E278F51BD7A6336334',
    'envfs.cpp': '9D6798AD1BE295C44283B11B1FEA5456564FC1447A1710BBED80DD7EFAE5255B',
    'directoryrefresher.cpp': 'E4695759C529C2D099CD28D39DE48ECF22862DEE59B38CF7462A3B6A6AF87E44',
})


def pool(header):
    """Replace the 1 ms retry loops. Observe completion *before* the busy scan."""
    header = once(header, '#include <thread>', '#include <thread>\n#include <atomic>')
    header = once(header, 'void setMax(std::size_t n) { m_threads.resize(n); }',
                  '''void setMax(std::size_t n) {
    while (m_threads.size() > n) m_threads.pop_back();
    while (m_threads.size() < n) m_threads.emplace_back(m_completed);
  }''')
    header = once(header, '    std::thread thread;', '''    std::atomic_uint64_t& completed;
    std::thread thread;''')
    header = once(header, '    ThreadInfo() : busy(true),',
                  '''    explicit ThreadInfo(std::atomic_uint64_t& counter)
        : completed(counter), busy(true),''')
    header = once(header, '  std::list<ThreadInfo> m_threads;',
                  '''  std::atomic_uint64_t m_completed{0};
  std::list<ThreadInfo> m_threads;''')
    header = once(header, '      bool done = true;',
                  '''      const auto prior = m_completed.load();
      bool done = true;''')
    header = once(header, '    for (;;) {\n      for (auto& ti : m_threads) {',
                  '''    for (;;) {
      const auto prior = m_completed.load();
      for (auto& ti : m_threads) {''')
    if header.count('busy = false;') != 1 or header.count('busy  = false;') != 1:
        raise ValueError('pool completion changed')
    header = header.replace('busy = false;', 'releaseSlot();')
    header = header.replace('busy  = false;', 'releaseSlot();')
    header = once(header, '    void run()\n    {',
                  '''    void releaseSlot() {
      busy = false;
      completed.fetch_add(1);
      completed.notify_all();
    }

    void run()
    {''')
    wait = 'std::this_thread::sleep_for(std::chrono::milliseconds(1));'
    if header.count(wait) != 2:
        raise ValueError('pool retries changed')
    return header.replace(wait, 'm_completed.wait(prior);')


def inputs(src):
    meth = original(src, 'modinforegular.cpp').split('void ModInfoRegular::readMeta()',1)[1]
    meth = meth.split('void ModInfoRegular::saveMeta()',1)[0]
    raw = once(meth[meth.index('{')+1:meth.rindex('}')], 'QDateTime::currentDateTimeUtc()', 'clock')
    result = render(src)
    return {
        **result,
        'Direct.inc': raw,
        'TestApply.inc': once(result['Apply.inc'], 'QDateTime::currentDateTimeUtc()', 'clock'),
        'Startup.h': (BASE/'Startup.h').read_text(encoding='utf-8'),
        'BaselinePool.h': once(original(src, 'envfs.h'), '#include "thread_utils.h"', ''),
        'EventPool.h': once(pool(original(src, 'envfs.h')), '#include "thread_utils.h"', ''),
    }



def candidate(src):
    result = render(src)
    info = once(original(src, 'modinfo.cpp'), '#include "modinfo.h"',
                '#include "modinfo.h"\n#include "Startup.h"')
    info = once(info, '''    while (modIter.hasNext()) {
      createFrom(QDir(modIter.next()), core);
    }''', '''    if (MoStartup::enabled() && refreshThreadCount > 1) {
      std::vector<QString> paths;
      while (modIter.hasNext()) {
        paths.push_back(QDir(modIter.next()).absolutePath());
      }
      MoStartup::loadMods(paths, core.managedGame()->gameShortName(),refreshThreadCount,
        [&](const QString& path) { createFrom(QDir(path),core); });
    } else {
      while (modIter.hasNext()) {
        createFrom(QDir(modIter.next()),core);
      }
    }''')
    info = once(info, '  s_Overwrite = nullptr;', '  s_Overwrite = nullptr;\n  MoStartup::FolderJob folderJob;')
    info = once(info, '      MoStartup::loadMods(', '      folderJob.begin(mods, paths);\n      MoStartup::loadMods(')
    info = once(info, '  updateIndices();\n}\n\nvoid ModInfo::updateIndices()',
                '  updateIndices();\n  folderJob.finish();\n}\n\nvoid ModInfo::updateIndices()')
    result['modinfo.cpp'] = info
    fields = once(original(src, 'modinforegular.h'), '#include <limits>',
                  '#include <limits>\n#include "Stamp.h"')
    result['modinforegular.h'] = once(fields, '  NexusBridge m_NexusBridge;',
                                     '  NexusBridge m_NexusBridge;\n  MoStartup::Stamp m_noTweaks;')
    regular = once(original(src, 'modinforegular.cpp'), '#include "modinforegular.h"',
                   '#include "modinforegular.h"\n#include "Startup.h"')
    regular = once(regular, '  readMeta();', '''  if (auto* prepared = MoStartup::Handoff::take(m_Path,m_GameName)) {
    auto& data = *prepared;
#include "Apply.inc"
    if (data.noTweaks) m_noTweaks = data.identity;
  } else {
    readMeta();
  }''')
    for func in ('readMeta','saveMeta'):
        marker = 'void ModInfoRegular::' + func + '()\n{'
        if func == 'readMeta':
            regular = once(regular, marker, marker + '\n  m_noTweaks.reset();')
        else:
            regular = once(regular, marker, marker + '\n  if (m_MetaInfoChanged) m_noTweaks.reset();')
    marker = 'std::vector<QString> ModInfoRegular::getIniTweaks() const\n{'
    regular = once(regular, marker, marker + '''
  if (m_noTweaks && m_noTweaks == MoStartup::stamp(absolutePath())) {
    return {};
  }''')
    result['modinforegular.cpp'] = regular
    result['envfs.h'] = pool(original(src, 'envfs.h'))
    for head in ('Stamp.h','Startup.h'):
        result[head] = (BASE / head).read_text(encoding='utf-8')
    return result


def materialize(src, dest, trial=None):
    import shutil
    src, dest = src.resolve(),dest.resolve()
    if src == dest or dest.is_relative_to(src) or src.is_relative_to(dest):
        raise ValueError('source and copy must be separate')
    expected = candidate(src)
    if trial is not None:
        if not re.fullmatch(r'\w+Trial',trial):
            raise ValueError('unexpected test identity')
        name=(BASE.parents[1]/'.local'/trial/'state/attempts').absolute().as_posix()
        if ')' in name or '"' in name:
            raise ValueError('unsupported literal')
        expected['Startup.h'] = once(expected['Startup.h'], 'u8R"mo2()mo2"',
                                    'u8R"mo2('+name+')mo2"')
    if not dest.exists():
        shutil.copytree(src, dest)
        (dest / 'local-source-copy.txt').write_text('MO2-2.5.2-test\n',encoding='utf-8')
    if (dest/'local-source-copy.txt').read_text(encoding='utf-8') != 'MO2-2.5.2-test\n':
        raise ValueError('unexpected directory')
    write(dest, expected)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--variant', type=Path)
    parser.add_argument('--trial-name')
    args = parser.parse_args()
    if args.variant:
        materialize(args.source, args.variant, args.trial_name)
    write(args.out, inputs(args.source))
