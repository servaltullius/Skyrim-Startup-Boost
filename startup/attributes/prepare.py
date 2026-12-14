"""Only repeated live-confirmed reads in the same launch qualify for the trial."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.catalog import integrated as parent
from startup.traversal import prepare as base
WORK=ROOT/'.local/attributes50'


def native(s):
    edit=base.edit
    s=edit(s,'#include "../Cost.h"','#include "../Cost.h"\n#include "../Query.h"')
    for call in ('NtQueryAttributesFile','NtQueryFullAttributesFile'):
        for args,when in [('oa','fr == FastNtRerouteResult::Redirected'),
                           ('adjustedAttributes.get()','redir.redirected && callContext.active()')]:
            orig='res = ::'+call+'('+args+', FileInformation);'
            repl='''if ('''+when+''') {
        res = ::startup::projection::query('''+args+''', FileInformation, [&]() {
            return ::'''+call+'''('''+args+''', FileInformation);
        });
      } else {
        '''+orig+'''
      }'''
            s=edit(s,orig,repl)
    return s


def make():
    parent.WORK=WORK
    parent.make()
    folder=WORK/'src/usvfs_dll'
    for name in ('Query.h','Projection.h','Lookup.inl'):
        (folder/name).write_bytes((HERE/name).read_bytes())
    spec=folder/'startup.def'
    spec.write_text(spec.read_text()+'    usvfsStartupPathsV1 @119\n',encoding='ascii')
    p=folder/'hooks/directory_scan.cpp'
    s=p.read_text('utf8')
    s=base.edit(s,'#include "../Index.h"','#include "../Index.h"\n#include "../Projection.h"')
    key='  const std::wstring& pathKey() const noexcept'
    s=base.edit(s,key,'''  bool sample(const std::wstring& name,::startup::projection::Metadata& out,const std::byte*& token) const {
    if (m_recordClass != FileFullDirectoryInformation)return false;
    const auto found=m_recordPlaces.find(name);
    if(found==m_recordPlaces.end())return false;
    token=m_records.data()+found->second.offset;
    return ::startup::projection::Metadata::decode(token,found->second.size,out);
  }
'''+key)
    s=base.edit(s,'#include "../Report.inl"','#include "../Report.inl"\n#include "../Lookup.inl"')
    p.write_text(s,encoding='utf8')
    p=folder/'hooks/ntdll.cpp'
    p.write_text(native(p.read_text('utf8')),encoding='utf8')


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),'usvfsStartupBulkV1':117,'usvfsStartupViewV2':118,
                           'usvfsStartupPathsV1':119}:
        raise ValueError('exports')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid args')
