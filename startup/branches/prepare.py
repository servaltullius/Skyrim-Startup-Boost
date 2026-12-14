"""Create a separate MO2 build. Skip only physical attribute probes of proven absent parents."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.scratchio import prepare as scratch
from startup.traversal.prepare import edit
from startup.rootcheck.prepare import pin
from startup.vfsbudget.prepare import PINS

WORK=ROOT/'.local/branches89'


def patch(s,extended):
    name='GetFileAttributesExW' if extended else 'GetFileAttributesW'
    begin=s.index(' WINAPI usvfs::hook_'+name+'(')
    end=s.index('\n}\n',begin)
    body=s[begin:end]
    call=body.index('  res = ::'+name+'(reroute.fileName()')
    first=body.rindex('  PRE_REALCALL' if extended else '  if (reroute.wasRerouted())',0,call)
    last=body.index('  DWORD originalError = callContext.lastError();',call)
    old=body[first:last].rstrip()
    if old.count('PRE_REALCALL')!=1 or old.count('POST_REALCALL')!=1:
        raise ValueError('unexpected lookup branch')
    args=' && fInfoLevelId==GetFileExInfoStandard && lpFileInformation' if extended else ''
    invalid='FALSE' if extended else 'INVALID_FILE_ATTRIBUTES'
    body=body[:first]+'''  ::startup::branches::Ticket proof{};
  if (!reroute.wasRerouted() && lpFileName && !isFastRuntimeDisabled()'''+args+''') {
    proof=::startup::branches::session.decide(lpFileName,reroute.realPath(),[](const auto& read){
      usvfs::FunctionGroupLock physicalOnly(usvfs::MutExHookGroup::ALL_GROUPS);
      return read();
    });
  }
  if (proof.decision==::startup::branches::Decision::skip) {
    res = '''+invalid+''';
    ::SetLastError(ERROR_PATH_NOT_FOUND);
    callContext.updateLastError(ERROR_PATH_NOT_FOUND);
  } else {
'''+''.join('  '+line+'\n' for line in old.splitlines())+'''  }
  ::startup::branches::session.compare(proof,res!='''+invalid+''',callContext.lastError());

'''+body[last:]
    return s[:begin]+body+s[end:]


def build():
    if WORK.exists() or WORK.is_symlink():raise ValueError('clean working tree required')
    scratch.WORK=WORK
    scratch.install()
    folder=WORK/'src/usvfs_dll'
    for n in ('hooks/ntdll.cpp','fast_runtime.h'):
        pin(folder/n,PINS[n])
    (folder/'BranchGuard.h').write_bytes((HERE/'BranchGuard.h').read_bytes())
    (folder/'BranchName.h').write_bytes((HERE.parent/'rootcheck/Path.h').read_bytes())
    (folder/'BranchPath.h').write_text(edit((HERE/'BranchPath.h').read_text('utf8'),
         '#include "../rootcheck/Path.h"','#include "BranchName.h"'),encoding='utf8')
    k=folder/'hooks/kernel32.cpp'
    s=edit(pin(k,PINS['hooks/kernel32.cpp']),'#include "../Cost.h"',
           '#include "../Cost.h"\n#include "../BranchGuard.h"')
    k.write_text(patch(patch(s,True),False),encoding='utf8')
    f=folder/'Report.inl'
    s=edit(pin(f,PINS['Report.inl']),'#include "Storage.h"','#include "Storage.h"\n#include "BranchGuard.h"')
    s=edit(s,'inline unsigned storageMode = 0;','inline unsigned storageMode = 0,branchMode = 0;')
    call='    pathscratch::paths.begin(static_cast<pathscratch::Mode>(storageMode));'
    s=edit(s,call,call+r'''
    auto verifyBranch=file(L"Data\\SKSE\\Plugins\\SkyrimStartupBranches.audit");
    auto useBranch=file(L"Data\\SKSE\\Plugins\\SkyrimStartupBranches.fast");
    branchMode=verifyBranch==1 && useBranch==0?1u:verifyBranch==0 && useBranch==1?2u:0u;
    if(branchMode){
        usvfs::FunctionGroupLock physicalOnly(usvfs::MutExHookGroup::ALL_GROUPS);
        branches::session.begin(static_cast<branches::Mode>(branchMode),
                                std::filesystem::current_path().native());
    }''')
    s=edit(s,'    const auto pid=::GetCurrentProcessId();','''    const auto pid=::GetCurrentProcessId();
    const auto bstat=branches::session.stop();
    log->info("STARTUPBRANCH1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
        pid,branchMode,bstat.armed,bstat.examined,bstat.odd,bstat.relative,bstat.game,bstat.data,
        bstat.queries,bstat.absent,bstat.changes,bstat.failed,bstat.pending,bstat.checked,
        bstat.different,bstat.used,bstat.wrongCwd,bstat.unknownStatus);''')
    f.write_text(s,encoding='utf8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        scratch.integrated.WORK=WORK
        scratch.integrated.verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
