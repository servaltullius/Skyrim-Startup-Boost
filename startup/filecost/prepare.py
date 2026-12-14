"""Use the #49 startup build to measure virtual reads and unsuccessful opens in-process."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))

from startup.catalog import integrated
from startup.traffic.prepare import KINDS
from startup.route.prepare import NARROW
from startup.traversal import prepare as base

WORK=ROOT/'.local/filecost66'
EXPORT='usvfsStartupCostV1'
INSTRUMENTED={
    'NtOpenFile':('NTSTATUS','meter.nt(value);'),
    'NtCreateFile':('NTSTATUS','meter.nt(value);'),
    'NtQueryInformationByName':('NTSTATUS','meter.nt(value);'),
    'NtQueryAttributesFile':('NTSTATUS','meter.nt(value);'),
    'NtQueryFullAttributesFile':('NTSTATUS','meter.nt(value);'),
    **{'GetFileAttributes'+suffix:('DWORD','meter.win(value!=INVALID_FILE_ATTRIBUTES);') for suffix in 'AW'},
    **{'GetFileAttributesEx'+suffix:('BOOL','meter.win(value!=FALSE);') for suffix in 'AW'},
    'FindFirstFileExW':('HANDLE','meter.win(value!=INVALID_HANDLE_VALUE);')
}


def insert(s,name,kind):
    signature='WINAPI usvfs::hook_'+name+'('
    if s.count(signature)!=1:raise ValueError('function drift '+name)
    pos=s.index('\n{',s.index(signature))+2
    body='\n  using K=::startup::census::Kind;\n  ::startup::census::Measure meter('+kind+');'
    if name.startswith('Nt'):
        if not name.startswith('NtQueryDirectory'):
            directory={'NtOpenFile':',bool(OpenOptions&FILE_DIRECTORY_FILE)',
                       'NtCreateFile':',bool(CreateOptions&FILE_DIRECTORY_FILE)'}.get(name,'')
            body+='\n  meter.native(ObjectAttributes'+directory+');'
    else:
        call='ansi' if name.endswith('A') else 'name'
        body+='\n  meter.'+call+'(lpFileName);'
    if name in INSTRUMENTED:
        # Capture only the high-level success class of the original call. The
        # enclosed code retains all its guards, errors and conditional returns.
        end=s.index('\n}',pos)
        original=s[pos:end]
        if any(k in original for k in ('__try','_ReturnAddress','\n{','__FUNCTION__','__func__')):
            raise ValueError('review body '+name)
        result,status=INSTRUMENTED[name]
        body+='\n  const auto value=[&]() -> '+result+' {'+original+'\n  }();\n  '+status+'\n  return value;'
        pos=end
        start=s.index('\n{',s.index(signature))+2
    else:start=pos
    return s[:start]+body+s[pos:]


def prepare_header(folder):
    for inc in ('Profiles.h','Group.h'):
        (folder/inc).write_bytes((HERE.parent/'census'/inc).read_bytes())
    s=(HERE.parent/'census/Census.h').read_text('utf8')
    extra=r'''
    std::uint16_t outcome{};
    static std::uint16_t category(bool ok,DWORD error) noexcept {
        if(ok) return 1;
        return (error==ERROR_FILE_NOT_FOUND || error==ERROR_PATH_NOT_FOUND)?2:3;
    }
'''
    s=base.edit(s,'class Measure {',NARROW+'\nclass Measure {'+extra)
    s=base.edit(s,'    void name(LPCWSTR p,',r'''    void nt(LONG status) noexcept {
        if(!rec)return;
        auto c=static_cast<DWORD>(status);
        outcome=status>=0?1:((c==0xC0000034UL||c==0xC000003AUL||c==0xC000000FUL)?2:3);
    }
    void win(bool ok) noexcept { if(rec) outcome=category(ok,GetLastError()); }
    void ansi(LPCSTR p) noexcept { if(rec) group=narrow(p); }
    void name(LPCWSTR p,''')
    s=base.edit(s,'                row.group=group;','''                if (group.root==Root::other) group.identity=0;
                row.group=group;
                row.reserved=outcome;''')
    # Measuring a path must not affect GetLastError on entry to the original body.
    s=base.edit(s,'        current=&group;', '        const auto saved=GetLastError();\n        current=&group;')
    s=base.edit(s,'        begin=clockNs();','        begin=clockNs();\n        SetLastError(saved);')
    (folder/'Census.h').write_text(s,encoding='utf8')


def labels(folder):
    scan=folder/'hooks/directory_scan.cpp'
    s=scan.read_text('utf8')
    key='#include "../Cost.h"'
    s=base.edit(s,key,key+'\n#include "../Census.h"')
    key='  std::wstring m_sourcePath;'
    s=base.edit(s,key,key+'\n  ::startup::census::Name m_group{};\n  std::atomic_bool m_firstCensus{true};')
    key='  const UnicodeString virtualPath = ntdllHandleTracker.lookup(query.handle,&m_sourcePath);'
    s=base.edit(s,key,key+'''
  if (::startup::census::current) {
    m_group=::startup::census::describe(std::wstring_view(static_cast<LPCWSTR>(virtualPath),virtualPath.size()),true,
                       m_pattern ? std::wstring_view(*m_pattern) : std::wstring_view());
  }''')
    key='NTSTATUS DirectoryScan::query(const DirectoryQuery& query)\n{'
    s=base.edit(s,key,key+'''
  if (auto* group=::startup::census::current; group && !group->identity) {
    *group=m_group;
    if (!m_firstCensus.exchange(false)) {
      group->kind=::startup::census::Ext::none;
      group->identity=0;
    }
  }''')
    scan.write_text(s,encoding='utf8')


def make():
    if WORK.is_symlink() or WORK.resolve().parent!=(ROOT/'.local').resolve():raise ValueError('path')
    integrated.WORK=WORK
    integrated.make()
    folder=WORK/'src/usvfs_dll'
    prepare_header(folder)
    labels(folder)
    spec=folder/'startup.def'
    spec.write_text(spec.read_text()+'    '+EXPORT+' @119\n',encoding='ascii')
    for file,apis in KINDS.items():
        p=folder/'hooks'/file
        s=p.read_text('utf8')
        key='#include "../Cost.h"'
        s=base.edit(s,key,key+'\n#include "../Census.h"')
        for name,kind in apis.items():s=insert(s,name,kind)
        if file=='ntdll.cpp':
            s+='\nextern "C" BOOL WINAPI '+EXPORT+'(::startup::census::Recorder* data,std::size_t size) noexcept {\n'
            s+='    return ::startup::census::change(data,size);\n}\n'
        p.write_text(s,encoding='utf8')
    print('instrumented',sum(map(len,KINDS.values())),'outcome',len(INSTRUMENTED))


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),integrated.cat.NAME:117,
                           'usvfsStartupViewV2':118,EXPORT:119}:
        raise ValueError('interface')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('usage: prepare.py [--verify]')
