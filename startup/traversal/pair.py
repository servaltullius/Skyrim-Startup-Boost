"""Use the tkl.3 exact-name reuse on ParallelUSVFS and watch missing physical roots."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal.prepare import WORK, SOURCE, edit, prepare
sys.path.insert(0,str(HERE.parent/'scan'))
from variant import tracked,transform


def pair(s):
    decl='  explicit VirtualEntryReader(const std::vector<VirtualMatch>& matches,'
    tmp='  explicit VirtualEntryReader(const std::vector<VirtualMatch>& matches);'
    i=s.index(decl)
    old=s[i:s.index(';',i)+1]
    s=edit(s,old,tmp)
    dcl='  NTSTATUS fill(const DirectoryQuery& query, DirectoryOutput& output);'
    alias='  NTSTATUS fill(const DirectoryQuery& query, HANDLE source, DirectoryOutput& output);'
    call='    const NTSTATUS status = m_regular->fill(query, output);'
    alt='        m_regular->fill(query, source.handleOr(query.handle), output);'
    s=edit(s,call,alt)
    s=s.replace(dcl,alias,1)
    s=transform(s,2)
    s=edit(s,tmp,old)
    s=edit(s,alt,call)
    s=edit(s,alias,dcl)
    s=edit(s,'#define SCAN_MODE 17','#define SCAN_MODE 19')
    s=edit(s,'noexcept {return ScanStats::measuring();}',
           'noexcept {return ScanStats::measuring() && StartupTree::enabled;}')
    marker='  StartupCost::Scope startupTiming(StartupCost::regular_open);'
    pos=s.index('  if (!usvfs::isFastRuntimeDisabled()) {',s.index(marker))
    return s[:pos]+'''  if (StartupCost::on() && StartupTree::enabled && !usvfs::isFastRuntimeDisabled()) {
    const std::wstring_view p(static_cast<LPCWSTR>(virtualPath),virtualPath.size());
    const auto tree=StartupTree::classify(p);
    if(tree.slot>=0) {
      const InternalIoScope internal;
      if(StartupTree::watch.lookup(tree,[](const std::wstring& top){
          const auto physical=openScanDirectory(top);
          return !physical.handle.isValid() && physical.status==STATUS_OBJECT_NAME_NOT_FOUND;
      })) return {OwnedHandle(),true};
    }
  }
'''+s[pos:]


def targeted(s):
    # ParallelUSVFS has a second read-only open path. The selected source is
    # already available as a counted NT string. Copy it before the stack expires.
    helper='''static std::wstring selectedDirectory(ULONG options, const UNICODE_STRING& nt) noexcept {
    if ((options&FILE_DIRECTORY_FILE)==0 || !collectingSkyrimDirectories() ||
        nt.Length==0 || nt.Length%sizeof(WCHAR)!=0 || !nt.Buffer) return {};
    try {
        const std::wstring_view source(nt.Buffer,nt.Length/sizeof(WCHAR));
        if (source.find(L'\\0')==source.npos) return std::wstring(source);
    } catch (...) {}
    return {};
}
'''
    marker='NTSTATUS ntdll_mess_NtOpenFile('
    s=edit(s,marker,helper+marker)
    for verb,options in (('Open','OpenOptions'),('Create','CreateOptions')):
        i=s.index('NTSTATUS WINAPI usvfs::hook_Nt'+verb+'File(')
        i=s.index('if (fr == FastNtRerouteResult::Redirected) {',i)
        j=s.index('} else if (!isNonDir',i)
        segment=s[i:j]
        target='ObjectAttributes->ObjectName->Length / sizeof(WCHAR)));'
        patch='ObjectAttributes->ObjectName->Length / sizeof(WCHAR)), selectedDirectory('+options+', st.usOut));'
        s=s[:i]+edit(segment,target,patch)+s[j:]
    return s


def diagnose(s):
    s=edit(s,'    if(data.empty() || m_sources.empty() || query.isSingleEntry() || m_nextEntry) return;',
       '''    if(!StartupTree::enabled) return;
    ++StartupTree::stats.entered;
    if(data.empty() || m_sources.empty() || query.isSingleEntry() || m_nextEntry) return;
    ++StartupTree::stats.eligible;''')
    s=edit(s,'    if(actual.empty()) return;',r'''    if(actual.empty()) ++StartupTree::stats.noSource;
    if(actual.ends_with(LR"(\.)")) {++StartupTree::stats.dot; actual.remove_suffix(2);}
    if(actual.ends_with(LR"(\)")) {++StartupTree::stats.slash; actual.remove_suffix(1);}''')
    s=edit(s,'    for (auto& source:m_sources) source.prime(layout,data,actual,stats);',
       r'''    const auto at=stats.v[ScanStats::primes];
    if (!actual.empty()) {
      for (auto& source:m_sources) source.prime(layout,data,actual,stats);
      if (stats.v[ScanStats::primes]!=at) { ++StartupTree::stats.first; return; }
    }
    // Diagnostic only. A failed name comparison must not suppress the normal query.
    WCHAR path[1024];
    auto n=GetFinalPathNameByHandleW(query.handle,path,1024,FILE_NAME_OPENED|VOLUME_NAME_DOS);
    if (!n || n>=1024) return;
    ++StartupTree::stats.finalName;
    auto physical=std::wstring_view(path,n);
    if (physical==actual) return;
    ++StartupTree::stats.different;
    if (physical.ends_with(LR"(\)")) physical.remove_suffix(1);
    for(auto& source:m_sources) source.prime(layout,data,physical,stats);
    if (stats.v[ScanStats::primes]!=at) ++StartupTree::stats.second;''')
    s=edit(s,'       !sameDirectory(actual,m_path)) return;',r'''       !sameDirectory(actual,m_path)) return;
    ++StartupTree::stats.exact;''')
    return s


def make():
    prepare()
    base=WORK/'src/usvfs_dll'
    for file in ('hooks/ntdll.cpp','hooks/handle_tracker.h','hooks/directory_scan.cpp'):
        target=base/file
        s=target.read_text(encoding='utf-8')
        new=diagnose(pair(s)) if file.endswith('directory_scan.cpp') else tracked(s,file)
        if file.endswith('ntdll.cpp'):
            new=targeted(new)
        target.write_text(new,encoding='utf8')
    for src in (HERE/'Watch.h',HERE/'Absent.h',HERE.parent/'scan/SameDirectory.h'):
        (base/src.name).write_bytes(src.read_bytes())
    p=base/'ScanStats.inl'
    s=edit(p.read_text(encoding='utf8'),'    result.mode=SCAN_MODE;', '''    wchar_t optOut[4]{};
    const auto size=GetEnvironmentVariableW(L"SKYRIM_STARTUP_NO_PAIR",optOut,4);
    const DWORD marker=GetFileAttributesW(L"Data\\\\SKSE\\\\Plugins\\\\SkyrimStartupPair.off");
    const DWORD error=GetLastError();
    StartupTree::enabled=(size==0 && marker==INVALID_FILE_ATTRIBUTES &&
                          (error==ERROR_FILE_NOT_FOUND || error==ERROR_PATH_NOT_FOUND));
    result.mode=StartupTree::enabled ? SCAN_MODE : 17;''')
    p.write_text(s,encoding='utf8')
    p=base/'Cost.h'
    s=edit(p.read_text(encoding='utf8'),'#include <array>','#include <array>\n#include "Watch.h"')
    s=edit(s,'    const auto dt=now()-start;', '''    const auto dt=now()-start;
    StartupTree::watch.close();''')
    log='            log->info("STARTUPCOST1 {} {} {}{}",GetCurrentProcessId(),tid,dt,row);'
    s=edit(s,log,log+'''
            const auto& counts=StartupTree::stats;
            log->info("STARTUPPAIR1 {} {} {} {} {} {} {} {} {} {} {} {}",
                GetCurrentProcessId(),tid,counts.entered,counts.eligible,counts.noSource,
                counts.dot,counts.slash,counts.first,counts.finalName,counts.different,
                counts.second,counts.exact);
            auto& w=StartupTree::watch;
            log->info("STARTUPWATCH1 {} {} {} {} {} {}",GetCurrentProcessId(),tid,
                w.attempts,w.hits,w.signals,w.uncertain);''')
    p.write_text(s,encoding='utf8')


if __name__=='__main__':
    make()
