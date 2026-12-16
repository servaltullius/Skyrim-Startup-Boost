"""Build-time instrumentation for a private copy of the official MO2 2.5.2 sources."""
from pathlib import Path
import shutil
import sys

from startup.mo2native.prepare import once, original, pool


def sources(src, marker=None, *, always=False):
    header = pool(original(src, 'envfs.h'))
    header = once(header, '#include <atomic>', '''#include <atomic>
#include <chrono>
#include <cstdlib>
namespace RefreshStudy {
inline const bool event = std::getenv("SPS_REFRESH_EVENT") != nullptr;
using Clock = std::chrono::steady_clock;
struct Counter {
  std::atomic<long long> ns{0}, calls{0};
  void add(Clock::time_point start) {
    ns.fetch_add(std::chrono::duration_cast<std::chrono::nanoseconds>(
      Clock::now()-start).count(), std::memory_order_relaxed);
    calls.fetch_add(1, std::memory_order_relaxed);
  }
};
inline Counter opens, queries, closes, modSlots, drain, handles;
}''')
    if always:
        if marker is not None:
            raise ValueError('Conflicting refresh modes')
        header = once(header, 'std::getenv("SPS_REFRESH_EVENT") != nullptr', 'true')
    elif marker is not None:
        # DevBench starts MO2 through WMI, outside the calling shell's environment.
        path = marker.resolve().as_posix()
        if not path.isascii() or '"' in path:
            raise ValueError('Use an ASCII trial path without quotes')
        header = once(header, '#include <cstdlib>', '#include <fstream>')
        header = once(header, 'std::getenv("SPS_REFRESH_EVENT") != nullptr',
                      f'std::ifstream("{path}").good()')
    header = header.replace('m_completed.wait(prior);', '''if (RefreshStudy::event) m_completed.wait(prior);
      else std::this_thread::sleep_for(std::chrono::milliseconds(1));''')
    cpp = original(src, 'envfs.cpp')
    refresh = original(src, 'directoryrefresher.cpp')
    def instrument(text, first, last, name):
        start = text.index(first)
        end = text.index(last, start)+len(last)
        block = text[start:end]
        return once(text, block, f'const auto t_{name} = RefreshStudy::Clock::now();\n    '+block+
                    f'\n    RefreshStudy::{name}.add(t_{name});')
    for first, last, name in [('status = NtOpenFile(', 'FILE_OPEN_FOR_BACKUP_INTENT);','opens'),
                              ('status =\n        NtQueryDirectoryFile(', 'NULL, FALSE);','queries'),
                              ('NtClose(h);', ';','closes'),
                              ('auto& hc = g_handleClosers.request()', ';','handles')]:
        cpp = instrument(cpp, first, last, name)
    refresh = instrument(refresh, 'auto& mt = g_threads.request()', ';','modSlots')
    refresh = instrument(refresh, 'g_threads.waitForAll()', ';','drain')
    refresh = once(refresh, '  g_threads.setMax(m_threadCount);', '''  using namespace RefreshStudy;
  const auto beginRefresh = Clock::now();
  log::info("REFRESH_BEGIN event={} entries={}", int(RefreshStudy::event), entries.size());
  g_threads.setMax(m_threadCount);''')
    refresh = once(refresh,'RefreshStudy::drain.add(t_drain);','''RefreshStudy::drain.add(t_drain);
  log::info("REFRESH_END us={}", std::chrono::duration_cast<std::chrono::microseconds>(
      Clock::now()-beginRefresh).count());
  auto reportCounter = [](const char* key, const RefreshStudy::Counter& counter) {
    log::info("REFRESH_TOTAL {} calls={} us={}", key, counter.calls.load(), counter.ns.load()/1000);
  };
  reportCounter("modSlots", RefreshStudy::modSlots);
  reportCounter("drain", RefreshStudy::drain);
  reportCounter("handles", RefreshStudy::handles);
  reportCounter("opens", RefreshStudy::opens);
  reportCounter("queries", RefreshStudy::queries);
  reportCounter("closes", RefreshStudy::closes);''')
    return {'envfs.h':header, 'envfs.cpp':cpp, 'directoryrefresher.cpp':refresh}


if __name__ == '__main__':
    src, dest = map(Path, sys.argv[1:3])
    mode = sys.argv[3] if len(sys.argv)>3 else None
    changes = sources(src, Path(mode) if mode and mode!='--always' else None,
                      always=mode=='--always')
    shutil.copytree(src, dest)
    for name, text in changes.items():
        (dest/name).write_text(text, encoding='utf8')
