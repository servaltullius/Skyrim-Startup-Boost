"""Build the process-local physical directory reader on top of the measured #21 version."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal import prepare as base,pair
from startup.bulk import prepare as bulk
WORK=ROOT/'.local/catalog48'
NAME='usvfsStartupBulkV1'


def change(s):
    edit=base.edit
    s=bulk.change(s)
    s=edit(s,'#include "../Session.h"','#include "../Index.h"')
    s=edit(s,'  bool m_tentative{};','  bool m_background{};')
    s=s.replace('!m_tentative','!m_background').replace('= m_tentative ?','= m_background ?')
    s=edit(s,(HERE.parent/'bulk/Source.inl').read_text('utf8'),(HERE/'Source.inl').read_text('utf8'))
    s=edit(s,'#include "../Batch.h"','#include "../Start.inl"\n#include "../Report.inl"')
    i=s.index('  if (startup::bulk::enabled())')
    j=s.index('  // the skipped entries',i)
    s=s[:i]+s[j:]
    s=edit(s,'if (m_recordClass != layout.informationClass) {','''if (m_recordClass != layout.informationClass &&
      !::startup::catalog::supply(*this,layout,buffer)) {''')
    if 'm_tentative' in s or 'startup::bulk' in s:raise ValueError('unexpected source')
    return s


def make():
    pair.WORK=base.WORK=WORK
    pair.make()
    folder=WORK/'src/usvfs_dll'
    for f in [HERE/x for x in ('Guard.h','Index.h','Start.inl','Collect.inl','Report.inl')]+[HERE.parent/'ahead/WatchIO.h']:
        (folder/f.name).write_bytes(f.read_bytes())
    spec=folder/'startup.def'
    spec.write_text(spec.read_text()+'    '+NAME+' @117\n',encoding='ascii')
    scan=folder/'hooks/directory_scan.cpp'
    scan.write_text(change(scan.read_text('utf8')),encoding='utf8')
    nt=folder/'hooks/ntdll.cpp'
    s=nt.read_text('utf8')
    i=s.index('NTSTATUS WINAPI usvfs::hook_NtQueryDirectoryFile(')
    key='  HOOK_START_GROUP(MutExHookGroup::FIND_FILES)'
    j=s.index(key,i)
    nt.write_text(s[:j]+'''  if (isInternalDirectoryIo()) {
    return queryNative(query);
  }
'''+s[j:],encoding='utf8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        bulk.WORK=WORK
        bulk.verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid arguments')
