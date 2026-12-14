"""Build a private, caller-bound native directory enumeration trial."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal import prepare as base,pair
WORK=ROOT/'.local/bulk41'
NAME='usvfsStartupBulkV1'


def change(s):
    edit=base.edit
    s=edit(s,'#include "../Cost.h"','#include "../Cost.h"\n#include "../Session.h"')
    s=edit(s,'  void addFileName(std::wstring fileName)',(HERE/'Source.inl').read_text('utf8')+
           '  void addFileName(std::wstring fileName)')
    s=edit(s,'  std::unordered_set<std::wstring> m_fileNames;',
           '  bool m_tentative{};\n  std::unordered_set<std::wstring> m_fileNames;')
    # A failed speculative read is discarded. The subsequent ordinary read
    # reports it once with the normal logging and fallback policy.
    start=s.index('void SourceDirectory::read(')
    end=s.index('void SourceDirectory::keep(',start)
    body=s[start:end]
    if body.count('spdlog::get("hooks")->warn(')!=4:
        raise ValueError('source reader changed')
    body=body.replace('spdlog::get("hooks")->warn(','if(!m_tentative) spdlog::get("hooks")->warn(')
    a='  const std::string filePath =\n      ush::string_cast'
    body=edit(body,a,'  const std::string filePath = m_tentative ? std::string{} :\n      ush::string_cast')
    s=s[:start]+body+s[end:]
    s=edit(s,'struct VirtualMatch\n{','#include "../Batch.h"\nstruct VirtualMatch\n{')
    a='  // the skipped entries are dropped as the stock code dropped them;'
    s=edit(s,a,'''  if (startup::bulk::enabled()) {
    startup::bulk::parallel(query,layout,output,m_entries,m_nextEntry,m_sources);
  }
'''+a)
    return s


def prepare():
    pair.WORK=base.WORK=WORK
    pair.make()
    folder=WORK/'src/usvfs_dll'
    for name in ('Session.h','Batch.h','Plan.h'):
        (folder/name).write_bytes((HERE/name).read_bytes())
    spec=folder/'startup.def'
    spec.write_text(spec.read_text()+'    '+NAME+' @117\n',encoding='ascii')
    scan=folder/'hooks/directory_scan.cpp'
    scan.write_text(change(scan.read_text('utf8')),encoding='utf8')
    nt=folder/'hooks/ntdll.cpp'
    s=nt.read_text('utf8')
    i=s.index('NTSTATUS WINAPI usvfs::hook_NtQueryDirectoryFile(')
    key='  HOOK_START_GROUP(MutExHookGroup::FIND_FILES)'
    j=s.index(key,i)
    s=s[:j]+'''  if (isInternalDirectoryIo()) {
    return queryNative(query);
  }
'''+s[j:]
    nt.write_text(s,encoding='utf8')


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),NAME:117}:
        raise ValueError('unexpected library interface')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:prepare()
    else:raise ValueError('invalid arguments')
