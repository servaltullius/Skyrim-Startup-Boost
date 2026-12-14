"""Switch the unredirected physical-write filter from all-or-nothing to conservative ancestors."""
from pathlib import Path
import sys
import re

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from startup.traversal.prepare import WORK, SOURCE, edit, prepare


def splice(s,left,right,body):
    a=s.index(left)
    b=s.index(right,a)
    return s[:a]+body+s[b:]


def refine(s):
    s=edit(s,'#include "hookcallcontext.h"','#include "Prefix.h"\n#include "hookcallcontext.h"')
    s=edit(s,'      collectSourceDirs(ctx->redirectionTable().get(), *built);',
           '''      ++StartupRoots::rebuilds;
      std::string scratch;
      collectSourceDirs(ctx->redirectionTable().get(), *built, scratch);''')
    k=s.index('class MappedSourceRootFilter')
    pre,s=s[:k],s[k:]
    s=splice(s,'    if (snap->hasNonAsciiRoot) {','private:\n  static void collectSourceDirs',
        '''    ++StartupRoots::queries;
    if (snap->hasNonAsciiRoot || HookContext::generation()!=gen ||
        ctx->redirectionTable().structureEpoch()!=structureEpoch) {
      ++StartupRoots::unknown;
      return true;
    }
    std::wstring canonW;
    std::string canonU8, key;
    if (!fastCanonicalizePathW(physicalPathW, canonW, canonU8) ||
        StartupRoots::prefix(canonU8, false, key)==StartupRoots::Kind::invalid) {
      ++StartupRoots::unsupported;
      return true;
    }
    bool match=StartupRoots::intersects(snap->rootsLower, key);
    if (match) ++StartupRoots::matches;
    else ++StartupRoots::unrelated;
    return match;
  }

''')
    s=edit(s,'collectSourceDirs(const RedirectionTree::NodeT* node, Snapshot& out)',
           'collectSourceDirs(const RedirectionTree::NodeT* node, Snapshot& out, std::string& scratch)')
    s=splice(s,'      if (!isPureAscii(sv)) {','    for (auto it = node->filesBegin();',
        '''      const auto kind=StartupRoots::prefix(sv,!node->isDirectory(),scratch);
      if (kind==StartupRoots::Kind::invalid) {
        out.hasNonAsciiRoot = true;
        return;
      }
      if (kind==StartupRoots::Kind::broad) ++StartupRoots::truncated;
      if (out.rootsLower.empty() || out.rootsLower.back()!=scratch)
          out.rootsLower.push_back(scratch);
    }
''')
    s=edit(s,'collectSourceDirs(child, out);','collectSourceDirs(child, out, scratch);')
    s=splice(s,'    std::sort(out.rootsLower.begin(), out.rootsLower.end());',
             '  mutable std::shared_mutex m_mutex;',
             '''    StartupRoots::compact(out.rootsLower);
  }

''')
    return pre+s


def probe(s):
    s=edit(s,'#define SCAN_MODE 17','#define SCAN_MODE 18')
    marker='  StartupCost::add(StartupCost::folder_snapshot);'
    s=edit(s,marker,'''  if (StartupCost::on()) {
    if (usvfs::isStatCacheDisabled()) ++StartupRoots::inactive;
    StartupRoots::epoch.store(context->redirectionTable().physicalWriteStatEpoch());
  }
'''+marker)
    return edit(s,'    if (allowCachedStat) {\n      subNode->data().stat.tryRead(childStat);\n    }',
        '''    if (allowCachedStat) {
      subNode->data().stat.tryRead(childStat);
    }
    if (StartupCost::on()) {
      ++StartupRoots::candidates;
      usvfs::CachedFileStat tmp{};
      if (allowCachedStat ? childStat.isValid() : (subNode->data().stat.tryRead(tmp) && tmp.isValid()))
        ++StartupRoots::valid;
    }''')


def diagnostic(s):
    s=edit(s,'#include <array>','#include <array>\n#include "Prefix.h"')
    p='            log->info("STARTUPCOST1 {} {} {}{}",GetCurrentProcessId(),tid,dt,row);'
    return edit(s,p,p+'''
            log->info("STARTUPROOT1 {} {} {} {} {} {} {} {} {} {} {} {} {}",
                GetCurrentProcessId(),tid,StartupRoots::rebuilds.load(),
                StartupRoots::unknown.load(),StartupRoots::truncated.load(),StartupRoots::queries.load(),
                StartupRoots::matches.load(),StartupRoots::unrelated.load(),StartupRoots::unsupported.load(),
                StartupRoots::candidates.load(),StartupRoots::valid.load(),StartupRoots::inactive.load(),
                StartupRoots::epoch.load());''')


def make():
    prepare()
    base=WORK/'src/usvfs_dll'
    for path, func in [('fast_runtime.h',refine),('hooks/directory_scan.cpp',probe),('Cost.h',diagnostic)]:
        target=base/path
        out=func(target.read_text(encoding='utf8'))
        target.write_text(out,encoding='utf8')
    (base/'Prefix.h').write_bytes((HERE/'Prefix.h').read_bytes())


if __name__=='__main__':
    make()
