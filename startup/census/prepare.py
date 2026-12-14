"""Optional diagnostic VFS. Only aggregate path classes are exported to the log."""
import sys
from pathlib import Path
import hashlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traffic import prepare as foundation
from startup.traversal import prepare as base

WORK=ROOT/'.local/census33'
NAME='usvfsStartupCensusV1'


def generate():
    foundation.WORK=WORK
    foundation.NAME=NAME
    foundation.generate()
    folder=WORK/'src/usvfs_dll'
    for path in ('Profiles.h','Census.h','Group.h'):
        (folder/path).write_bytes((HERE/path).read_bytes())
    for file,api in foundation.KINDS.items():
        target=folder/'hooks'/file
        s=target.read_text(encoding='utf8').replace('startup::traffic','startup::census').replace('VfsMeasure.h','Census.h')
        for name,kind in api.items():
            if name.startswith('NtQueryDirectory'): continue
            if file=='ntdll.cpp':
                extra={'NtOpenFile':', (OpenOptions&FILE_DIRECTORY_FILE)!=0','NtCreateFile':', (CreateOptions&FILE_DIRECTORY_FILE)!=0'}.get(name,'')
                stmt='trafficMeter.native(ObjectAttributes'+extra+');'
            elif name.startswith('GetFileAttributes') and name.endswith('W') or name=='FindFirstFileExW':
                stmt='trafficMeter.name(lpFileName);'
            else:
                continue
            start=s.index('WINAPI usvfs::hook_'+name+'(')
            pos=s.index(';',s.index('::startup::census::Measure trafficMeter(',start))+1
            s=s[:pos]+'\n  '+stmt+s[pos:]
        target.write_text(s,encoding='utf8')
    target=folder/'hooks/directory_scan.cpp'
    src=target.read_text(encoding='utf8')
    src=base.edit(src,'#include "../Cost.h"','#include "../Cost.h"\n#include "../Census.h"')
    src=base.edit(src,'  std::wstring m_sourcePath;', '  ::startup::census::Name m_group{};\n  std::wstring m_sourcePath;')
    a='const UnicodeString virtualPath = ntdllHandleTracker.lookup(query.handle,&m_sourcePath);'
    src=base.edit(src,a,a+'''
  if (::startup::census::current) {
    m_group=::startup::census::describe(std::wstring_view(static_cast<LPCWSTR>(virtualPath),virtualPath.size()),true,
                       m_pattern ? std::wstring_view(*m_pattern) : std::wstring_view());
  }''')
    a='NTSTATUS DirectoryScan::query(const DirectoryQuery& query)\n{'
    src=base.edit(src,a,a+'''
  if (auto* group=::startup::census::current; group && !group->identity) *group=m_group;''')
    target.write_text(src,encoding='utf8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        path=WORK/'lib/usvfs_x64.dll'
        if base.symbols(path)!={**base.exports(),NAME:117}:
            raise ValueError('wrong exports')
        print('VFS',hashlib.sha256(path.read_bytes()).hexdigest().upper())
    elif not sys.argv[1:]:
        generate()
    else:
        raise SystemExit('usage: prepare.py [--verify]')
