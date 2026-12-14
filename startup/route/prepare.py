"""Keep the file tree guards intact, timing only a different local recursive lock."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.census import prepare as probe
from startup.traversal import prepare as base
from startup.traversal import pair
WORK=ROOT/'.local/route34'
NARROW=r'''inline Name narrow(LPCSTR p) noexcept {
    if(!p)return {};
    __try {
        wchar_t local[1024];
        std::size_t n=0;
        while (n<1024 && p[n]) {local[n]=static_cast<unsigned char>(p[n]);++n;}
        return n<1024?describe({local,n}):Name{};
    } __except(EXCEPTION_EXECUTE_HANDLER) {return {};}
}
'''
def refine(folder):
    path=folder/'Census.h'
    s=path.read_text(encoding='utf8')
    s=base.edit(s,'class Measure {',NARROW+'\nclass Measure {')
    key='    void name(LPCWSTR p,'
    s=base.edit(s,key,'    void ansi(LPCSTR p) noexcept { if(rec) group=narrow(p); }\n'+key)
    path.write_text(s,encoding='utf8')
    path=folder/'hooks/kernel32.cpp'
    s=path.read_text(encoding='utf8')
    for name in ('GetFileAttributesA','GetFileAttributesExA','GetPrivateProfileStringA','GetPrivateProfileStringW','GetPrivateProfileSectionA','GetPrivateProfileSectionW'):
        start=s.index('WINAPI usvfs::hook_'+name+'(')
        pos=s.index(';',s.index('::startup::census::Measure trafficMeter(',start))+1
        action='ansi' if name.endswith('A') else 'name'
        s=s[:pos]+'\n  trafficMeter.'+action+'(lpFileName);'+s[pos:]
    path.write_text(s,encoding='utf8')
    path=folder/'hooks/directory_scan.cpp'
    s=path.read_text(encoding='utf8')
    key='  ::startup::census::Name m_group{};'
    s=base.edit(s,key,key+'\n  std::atomic_bool m_firstCensus{true};')
    key='  if (auto* group=::startup::census::current; group && !group->identity) *group=m_group;'
    s=base.edit(s,key,'''  if (auto* group=::startup::census::current; group && !group->identity) {
    *group=m_group;
    if (!m_firstCensus.exchange(false)) {
      group->kind=::startup::census::Ext::none;
      group->identity=0;  // continuations are not a second request for the same listing
    }
  }''')
    path.write_text(s,encoding='utf8')


def build(diag):
    if diag:
        probe.WORK=WORK
        probe.generate()
    else:
        pair.WORK=base.WORK=WORK
        pair.make()
    folder=WORK/'src/usvfs_dll'
    if diag: refine(folder)
    (folder/'LocalGate.h').write_bytes((HERE/'LocalGate.h').read_bytes())
    path=folder/'hookcontext.cpp'
    s=path.read_text(encoding='utf8')
    s=base.edit(s,'#include "hookcontext.h"','#include "hookcontext.h"\n#include "LocalGate.h"')
    s=base.edit(s,'  s_Instance = this;', '''  spdlog::get("usvfs")->info("STARTUPLOCAL1 {} {}",GetCurrentProcessId(),
                                ::startup::route::gate().enabled()?1:0);
  s_Instance = this;''')
    for k,v in (('s_Instance->m_Mutex.wait(200);','::startup::route::gate().enter(s_Instance->m_Mutex);'),
                ('instance->m_Mutex.signal();','::startup::route::gate().leave(instance->m_Mutex);')):
        if s.count(k)!=2: raise ValueError('guard count changed')
        s=s.replace(k,v)
    path.write_text(s,encoding='utf8')


if __name__=='__main__':
    diag='--plain' not in sys.argv
    if '--verify' in sys.argv:
        path=WORK/'lib/usvfs_x64.dll'
        expected=base.exports()
        if diag: expected[probe.NAME]=117
        if base.symbols(path)!=expected:
            raise ValueError('wrong exports')
        print('VFS',hashlib.sha256(path.read_bytes()).hexdigest().upper())
    else:build(diag)
