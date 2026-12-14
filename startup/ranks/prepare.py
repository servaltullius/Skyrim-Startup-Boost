"""Prepare a separate FastUSVFS source tree with checked integer search hints."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.branches import prepare as branches
from startup.traversal.prepare import edit
from startup.rootcheck.prepare import pin

WORK=ROOT/'.local/ranks100'
PINS={'shared/directory_tree.h':'86719924864F710028E44D0DE1DBC170A8B7CC636E673FCCEDD7700F83870FA1',
      'shared/tree_container.h':'A5AF19D63E5ED16C1C2B2B92D63C8029EC6A4392AA6BF33A703729BD1A164581',
      'usvfs_dll/maptracker.h':'5B077BEE9914F4B2D61A82D41551243FB9CA96D2AF1AA0D7B4F76EED2E2FC90F',
      'usvfs_dll/hooks/ntdll.cpp':'5FC61497634F1D853D1DC564A3F29CFE38E95EEB7C9863EDF7582BC6095394E4',
      'usvfs_dll/Report.inl':'F9C281B982994AC2092052ABC5B1FE3987648D7D676FE9CC1A84A3178A6AC91E'}


def node(s):
    s=edit(s,'#include "exceptionex.h"','#include "exceptionex.h"\n#include "Ranks.h"')
    start=s.index('  NodePtrT findNodeView(')
    stop=s.index('\n  }',start)+4
    alt=s[start:stop]
    signature='  NodePtrT findNodeView(std::string_view path, bool* parentIsDirOut = nullptr) const'
    alt=edit(alt,signature,'''  template<bool audit, bool borrow>
  NodePtrT rankedSearch(std::string_view path, bool* parentIsDirOut,
                         ::startup::ranks::Counts& stats) const''')
    alt=edit(alt,'    NodePtrT curPtr;','    NodePtrT curPtr;\n    unsigned depth=0;')
    alt=edit(alt,'      auto it = cur->m_Nodes.find(comp);',
             '      auto it = ::startup::ranks::run.table.lookup<audit>(cur->m_Nodes,comp,depth++,CILess{},stats);')
    alt=edit(alt,'      curPtr = it->second;\n      cur    = curPtr.get().get();','''      if constexpr (borrow) {
        cur = it->second.get().get();
      } else {
        curPtr = it->second;
        cur    = curPtr.get().get();
      }''')
    return s[:stop]+'\n\n'+alt+s[stop:]


SEARCH='''  // Call only where the original code already holds this tree via HookContext.
  // If cross-process acquisition timed out, use the application's own lookup.
  auto checkedLookup(std::string_view path, bool* parentOut) const
  {
    const auto root=get();
    auto& state=::startup::ranks::run;
    const auto option=state.option.load(std::memory_order_acquire);
    if(!option || m_rwHeldMode==0 || !m_rwReadDepth || m_rwWriteDepth ||
       state.fault.load(std::memory_order_acquire))
        return root->findNodeView(path,parentOut);
    const auto call=state.calls.fetch_add(1,std::memory_order_relaxed);
    ::startup::ranks::Counts stats{};
    if(option==2 && call>=4096 && (call&127u)!=0) {
        return root->template rankedSearch<false,BORROW>(path,parentOut,stats);
    }
    const auto saved=::GetLastError();
    bool candidate=false, original=false;
    auto quick=root->template rankedSearch<true,BORROW>(path,&candidate,stats);
    ::SetLastError(saved);
    auto expected=root->findNodeView(path,&original);
    state.report(stats,quick==expected && candidate==original,!!expected,original);
    if(parentOut)*parentOut=original;
    return expected;
  }'''


def container(s):
    signature='  const TreeT* operator->() const { return get(); }'
    return edit(s,signature,signature+'\n\n'+SEARCH.replace('BORROW','false'))


def report(s):
    line='inline unsigned storageMode = 0,branchMode = 0;'
    s=edit(s,line,line+'\ninline unsigned rankMode = 0;')
    key='    pathscratch::paths.begin(static_cast<pathscratch::Mode>(storageMode));'
    s=edit(s,key,key+r'''
    auto checkRank=file(L"Data\\SKSE\\Plugins\\SkyrimStartupRanks.audit");
    auto fastRank=file(L"Data\\SKSE\\Plugins\\SkyrimStartupRanks.fast");
    rankMode=checkRank==1 && fastRank==0?1u:checkRank==0 && fastRank==1?2u:0u;
    ::startup::ranks::run.begin(rankMode);''')
    key='    const auto bstat=branches::session.stop();'
    return edit(s,key,key+'''
    auto& row=::startup::ranks::run;
    auto rankActive=row.option.exchange(0,std::memory_order_acq_rel);
    log->info("STARTUPRANK1 {} {} {} {} {} {} {} {} {} {} {} {} {}",pid,rankMode,rankActive,
        row.fault.load(),row.calls.load(),row.checks.load(),row.wrong.load(),row.found.load(),
        row.parent.load(),row.steps.load(),row.tried.load(),row.proved.load(),row.misses.load());''')


def build():
    if WORK.exists() or WORK.is_symlink():raise ValueError('fresh output directory required')
    branches.WORK=WORK
    branches.build()
    base=WORK/'src'
    items={k:pin(base/k,v) for k,v in PINS.items()}
    for k,f in [('shared/directory_tree.h',node),('shared/tree_container.h',container),
                ('usvfs_dll/Report.inl',report)]:
        items[k]=f(items[k])
    k='usvfs_dll/maptracker.h'
    items[k]=edit(items[k],'table->findNodeView(result.m_RealPathUtf8,','table.checkedLookup(result.m_RealPathUtf8,')
    k='usvfs_dll/hooks/ntdll.cpp'
    for ctx in ('ctx','context'):
        before=ctx+'->redirectionTable()->findNodeView('
        items[k]=edit(items[k],before,ctx+'->redirectionTable().checkedLookup(')
    for k,data in items.items():(base/k).write_text(data,encoding='utf8')
    (base/'shared/Ranks.h').write_bytes((HERE/'Ranks.h').read_bytes())
    with (WORK/'CMakeLists.txt').open('a',encoding='utf8') as f:
        f.write('''
if(USVFS_RANK_TEST)
    add_executable(tree_ranks "${USVFS_RANK_TEST}/Replay.cpp")
    target_link_libraries(tree_ranks PRIVATE shared shlwapi)
    target_include_directories(tree_ranks PRIVATE src/usvfs_dll)
endif()
''')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        branches.scratch.integrated.WORK=WORK
        branches.scratch.integrated.verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
