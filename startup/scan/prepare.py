"""Generate a private measurement build from the hash-pinned local tkl.2 package."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]


def edit(s,old,new,count=1):
    if s.count(old)!=count:
        raise ValueError('Unexpected directory reader revision at '+repr(old))
    return s.replace(old,new)


def instrument(s,mode):
    s=edit(s,'using usvfs::UnicodeString;',f'''using usvfs::UnicodeString;
#define SCAN_MODE {mode}
#include "../ScanStats.inl"''')
    s=edit(s,'  bool m_isPassthrough = true;', '''  bool m_isPassthrough = true;
  ScanStats::Group* m_measure{};''')
    s=edit(s,'''  const std::optional<TreeDirectorySnapshot> snapshot =
      snapshotTreeDirectory(virtualPath);''','''  if (ScanStats::measuring()) {
    int index=ScanStats::classify(virtualPath);
    if(index>=0) m_measure=&ScanStats::result.group[index];
  }
  auto* g=m_measure;
  ScanStats::Scope build(g,ScanStats::buildNs);
  const auto t=g?ScanStats::now():0;
  const std::optional<TreeDirectorySnapshot> snapshot = snapshotTreeDirectory(virtualPath);
  if(g) g->v[ScanStats::snapshotNs]+=ScanStats::now()-t;''')
    s=edit(s,'  RegularSource regularSource = openRegularSource(query.handle, virtualPath);','''  const auto t0=g?ScanStats::now():0;
  RegularSource regularSource = openRegularSource(query.handle, virtualPath);
  if(g) {
    g->v[ScanStats::regularOpenNs]+=ScanStats::now()-t0;
    ++g->v[ScanStats::directories];
    g->v[ScanStats::dots]+=regularSource.isDotsOnly;
    g->v[ScanStats::initialSingle]+=query.isSingleEntry();
    g->v[ScanStats::wildcard]+=!m_pattern || *m_pattern==L"*";
    ScanStats::name(g->v[ScanStats::namesHash],
        std::wstring_view(static_cast<LPCWSTR>(virtualPath),virtualPath.size()));
  }
  ScanStats::Scope gather(g,ScanStats::gatherNs);''')
    s=edit(s,'  m_virtual = VirtualEntryReader(matches);','''  if(g) g->v[ScanStats::entries]+=matches.size();
  ScanStats::Current active(g);
  m_virtual = VirtualEntryReader(matches);''')
    s=edit(s,'      m_sources.emplace_back(sourcePath);','''      m_sources.emplace_back(sourcePath);
      if(auto* g=ScanStats::selected()) ++g->v[ScanStats::sources];''')
    s=edit(s,'  // set before the read, so that a directory','''  if(auto* g=ScanStats::selected()) g->v[ScanStats::singles]+=m_fileNames.size()==1;
  // set before the read, so that a directory''')
    s=edit(s,'  OpenedDirectory directory = openScanDirectory(m_path);','''  auto* g=ScanStats::selected();
  const auto t=g?ScanStats::now():0;
  OpenedDirectory directory = openScanDirectory(m_path);
  if(g){++g->v[ScanStats::sourceOpens];g->v[ScanStats::sourceOpenNs]+=ScanStats::now()-t;}''',2)
    s=edit(s,'    const NTSTATUS result = NtQueryDirectoryFile(','''    auto* g=ScanStats::selected();
    const auto t=g?ScanStats::now():0;
    const NTSTATUS result = NtQueryDirectoryFile(''')
    s=edit(s,'        m_pattern ? static_cast<PUNICODE_STRING>(*m_pattern) : nullptr, FALSE);','''        m_pattern ? static_cast<PUNICODE_STRING>(*m_pattern) : nullptr, FALSE);
    if(g){++g->v[ScanStats::sourceReads];g->v[ScanStats::sourceReadNs]+=ScanStats::now()-t;}''')
    s=edit(s,'  if (m_regular) {','''  auto* g=ScanStats::measuring()?m_measure:nullptr;
  ScanStats::Current active(g);
  if (m_regular) {
    ScanStats::Scope regular(g,ScanStats::regularNs);''')
    s=edit(s,'  return m_virtual.fill(query, output);','''  ScanStats::Scope virt(g,ScanStats::virtualNs);
  return m_virtual.fill(query, output);''')
    s=edit(s,'  return output.complete(fill(query, output), *query.statusBlock);','''  auto* g=ScanStats::measuring()?m_measure:nullptr;
  const auto t=g?ScanStats::now():0;
  const auto status=output.complete(fill(query, output), *query.statusBlock);
  if(g){
    g->v[ScanStats::queryNs]+=ScanStats::now()-t;
    ++g->v[ScanStats::queries];
    if(status==STATUS_SUCCESS && output.size()){
      ScanStats::capture(*g,findDirectoryRecordLayout(query.informationClass).value(),
          std::span(static_cast<const std::byte*>(query.buffer),output.size()));
    } else if(status==STATUS_BUFFER_OVERFLOW) ++g->v[ScanStats::overflows];
    else if(status!=STATUS_SUCCESS && status!=STATUS_NO_MORE_FILES && status!=STATUS_NO_SUCH_FILE)
      ++g->v[ScanStats::failures];
  }
  return status;''')
    return s


def prepare(mode):
    info=json.loads((ROOT/'verification/lookup/package.json').read_text(encoding='utf-8'))
    archive=ROOT/'dist'/info['archive']
    if sha256(archive.read_bytes()).hexdigest().upper()!=info['sha256']:
        raise ValueError('Wrong source archive')
    work=ROOT/'.local/usvfsScan'
    def put(rel,data):
        f=work/rel
        if not f.resolve().is_relative_to(work.resolve()):
            raise ValueError('Path outside build root')
        if not f.exists() or f.read_bytes()!=data:
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(data)
    with ZipFile(archive) as z:
        for m in z.infolist():
            if m.is_dir() or not m.filename.startswith('source/usvfs/'):
                continue
            rel=m.filename[len('source/usvfs/'):]
            data=z.read(m)
            if rel=='src/usvfs_dll/hooks/directory_scan.cpp':
                s=instrument(data.decode().replace('\r\n','\n'),mode)
                if mode:
                    from variant import transform
                    s=transform(s,min(mode,2))
                data=s.encode()
            if mode>=2 and rel in ('src/usvfs_dll/hooks/handle_tracker.h','src/usvfs_dll/hooks/ntdll.cpp'):
                from variant import tracked
                data=tracked(data.decode().replace('\r\n','\n'),rel).encode()
            if rel.endswith('usvfs_version.h'):
                data=edit(data,b'alpha.9-tkl.2',f'alpha.9-tkl.2-scan{mode}'.encode(),2)
            if mode==3 and rel=='src/usvfs_dll/CMakeLists.txt':
                put('src/usvfs_dll/scan.def',(HERE/'scan.def').read_bytes())
                data+=b'\ntarget_sources(usvfs_dll PRIVATE scan.def)\n'
            put(rel,data)
    for name in ['ScanStats.inl','ScanStats.h','SameDirectory.h']:
        put('src/usvfs_dll/'+name,(HERE/name).read_bytes())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',type=int,choices=(0,1,2,3))
    prepare(p.parse_args().mode)

