"""Stage a second private USVFS with identical mappings and per-scan storage."""
from pathlib import Path
import hashlib,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.shareddirs import prepare as base
from startup.traversal.prepare import edit

WORK=ROOT/'.local/entries108'
PINS={'directory_scan.cpp':'0D37EE0FFA4B602B5A6A9A174DB7B5DC7AC0834B3B29B52FEEF2316C56A4F1CE',
      'Report.inl':'F9C281B982994AC2092052ABC5B1FE3987648D7D676FE9CC1A84A3178A6AC91E'}


def report(s):
    s=edit(s,'#include "BranchGuard.h"','#include "BranchGuard.h"\n#include "EntryText.h"')
    token='    pathscratch::paths.begin(static_cast<pathscratch::Mode>(storageMode));'
    s=edit(s,token,token+r'''
    entries::state.selected.store(entries::mode(
        file(L"Data\\SKSE\\Plugins\\SkyrimStartupEntries.audit"),
        file(L"Data\\SKSE\\Plugins\\SkyrimStartupEntries.fast")));''')
    key='    const auto bstat=branches::session.stop();'
    return edit(s,key,'''    auto& es=entries::state;
    const auto em=es.selected.exchange(entries::Mode::old);
    log->info("STARTUPENTRY1 {} {} {} {} {} {} {} {} {} {}",
        pid,static_cast<unsigned>(em),es.texts.load(),es.ascii.load(),es.converted.load(),
        es.checked.load(),es.different.load(),es.moved.load(),es.bytes.load(),es.fallback.load());
'''+key)


def directory(s):
    for old,new in [
        ('    std::string linkTarget;\n    usvfs::CachedFileStat stat{};',
         '    std::string linkTarget;\n    usvfs::CachedFileStat stat{};\n    startup::entries::Text physical{};'),
        ('  std::vector<Child> children;', '''  std::vector<Child> children;
  std::string block;
  startup::entries::Mode mode=startup::entries::state.selected.load(std::memory_order_relaxed);'''),
        ('  snapshot.children.reserve(node->numNodes());','''  snapshot.children.reserve(node->numNodes());
  using namespace startup::entries;
  if(snapshot.mode!=Mode::old) snapshot.block.reserve((std::min)(snapshot.children.capacity(),std::size_t{8192})*96);'''),
        ('''    snapshot.children.push_back(
        {subNode->name(), std::string(linkTarget.c_str(), linkTarget.length()),
         childStat});''','''    Text physical{};
    if(snapshot.mode!=Mode::old) physical=Text::add(snapshot.block,linkTarget.c_str(),linkTarget.length());
    snapshot.children.push_back(
        {subNode->name(), snapshot.mode==Mode::move ? std::string{} :
                            std::string(linkTarget.c_str(),linkTarget.length()), childStat, physical});'''),
        ('  std::vector<VirtualMatch> matches;','''  std::vector<VirtualMatch> matches;
  using namespace startup::entries;
  Count count;
  const auto mode=snapshot.mode;
  const auto original=[](const char* s){return ush::string_cast<std::wstring>(s,ush::CodePage::UTF8);};
  if(mode!=Mode::old && (!pattern || *pattern==L"*"))matches.reserve(snapshot.children.size());'''),
        ('        ush::string_cast<std::wstring>(child.name, ush::CodePage::UTF8);',
         '        take(child.name,child.name,mode,count,original);'),
        ('{ush::string_cast<std::wstring>(child.linkTarget, ush::CodePage::UTF8),',
         '{take(mode==Mode::old?std::string_view(child.linkTarget):child.physical.get(snapshot.block),\\n              child.linkTarget,mode,count,original),'.replace('\\n','\n')),
        ('  const std::vector<VirtualMatch> matches = gatherVirtualEntries(', '  std::vector<VirtualMatch> matches = gatherVirtualEntries('),
        ('  m_virtual = VirtualEntryReader(matches, snapshot->statDirtyEpoch);',
         '  m_virtual = VirtualEntryReader(matches, snapshot->statDirtyEpoch, snapshot->mode);'),
        ('''explicit VirtualEntryReader(const std::vector<VirtualMatch>& matches,
                              std::uint64_t snapshotEpoch = 0);''','''explicit VirtualEntryReader(std::vector<VirtualMatch>& matches,
                              std::uint64_t snapshotEpoch, startup::entries::Mode mode);'''),
        ('''VirtualEntryReader::VirtualEntryReader(const std::vector<VirtualMatch>& matches,
                                       std::uint64_t snapshotEpoch)''','''VirtualEntryReader::VirtualEntryReader(std::vector<VirtualMatch>& matches,
                                       std::uint64_t snapshotEpoch, startup::entries::Mode mode)'''),
        ('  for (const VirtualMatch& match : matches) {','''  startup::entries::Count transfer;
  const auto consume=[&](std::wstring& value){return startup::entries::handoff(value,mode,transfer);};
  for (VirtualMatch& match : matches) {'''),
        ('{static_cast<size_t>(-1), match.realPath, {}, match.virtualName, match.stat}',
         '{static_cast<size_t>(-1), consume(match.realPath), {}, consume(match.virtualName), match.stat}'),
        ('''{sourceIndex->second, match.realPath, std::move(fileName),
                         match.virtualName, match.stat}''','''{sourceIndex->second, consume(match.realPath), std::move(fileName),
                         consume(match.virtualName), match.stat}''')]:
        s=edit(s,old,new)
    return s


def build():
    base.WORK=WORK
    base.build()
    folder=WORK/'src/usvfs_dll'
    for name,func in [('hooks/directory_scan.cpp',directory),('Report.inl',report)]:
        p=folder/name
        if hashlib.sha256(p.read_bytes()).hexdigest().upper()!=PINS[p.name]:raise ValueError('source drift '+name)
        s=func(p.read_text('utf8'))
        p.write_text(s,encoding='utf8')
    (folder/'EntryText.h').write_bytes((HERE/'EntryText.h').read_bytes())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        base.WORK=WORK
        base.verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
