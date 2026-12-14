"""Publish names the original application already enumerated during this launch."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.catalog import integrated as parent
from startup.traversal import prepare as base
WORK=ROOT/'.local/stream52'


def make():
    parent.WORK=WORK
    parent.make()
    folder=WORK/'src/usvfs_dll'
    for name in ('Capture.h','Records.h'):
        (folder/name).write_bytes((HERE/name).read_bytes())
    spec=folder/'startup.def'
    spec.write_text(spec.read_text()+'    usvfsStartupDirectoryFeedV1 @119\n',encoding='ascii')
    p=folder/'hooks/directory_scan.cpp'
    s=p.read_text('utf8')
    edit=base.edit
    s=edit(s,'#include "../ScanStats.inl"','#include "../ScanStats.inl"\n#include "../Capture.h"')
    s=edit(s,'  ScanStats::Group* m_measure{};','  ScanStats::Group* m_measure{};\n  unsigned m_capture{};')
    key='  m_isPassthrough = false;'
    s=edit(s,key,key+'''
  if(!replaced && m_measure && (!m_pattern || *m_pattern==L"*"))
    m_capture=::startup::stream::request(virtualPath);''')
    key='  const auto status=output.complete(fill(query, output), *query.statusBlock);'
    s=edit(s,key,key+'''
  if(m_capture && g) {
    ::startup::stream::observe(m_capture,findDirectoryRecordLayout(query.informationClass).value(),status,
        std::span(static_cast<const std::byte*>(query.buffer),status==STATUS_SUCCESS?output.size():0));
  }''')
    p.write_text(s,encoding='utf8')


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    if base.symbols(dll)!={**base.exports(),'usvfsStartupBulkV1':117,'usvfsStartupViewV2':118,
                           'usvfsStartupDirectoryFeedV1':119}:
        raise ValueError('exports')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:make()
    else:raise ValueError('invalid args')
