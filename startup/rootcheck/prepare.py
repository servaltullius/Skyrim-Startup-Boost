"""Create a separate MO2 build from v49, preserving all live tree lookups."""
from pathlib import Path
from hashlib import sha256
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT),str(HERE.parent/'ahead')]
from startup.catalog import integrated
from startup.traversal.prepare import edit

WORK=ROOT/'.local/top74'


def pin(f,value):
    if sha256(f.read_bytes()).hexdigest()!=value.lower():
        raise ValueError(str(f)+' original changed')
    return f.read_text('utf8')


def patch(s,ex,physical=False):
    name='GetFileAttributesExW' if ex else 'GetFileAttributesW'
    begin=s.index(' WINAPI usvfs::hook_'+name+'(')
    end=s.index('\n}\n',begin)
    body=s[begin:end]
    tag='  if (reroute.wasRerouted() && reroute.cachedStat().isValid() &&'
    scope=' && fInfoLevelId==GetFileExInfoStandard && lpFileInformation' if ex else ''
    result='FALSE' if ex else 'INVALID_FILE_ATTRIBUTES'
    intro='''  auto proposed = ::startup::roots::Choice::original;
  if (!reroute.wasRerouted() && lpFileName && !isFastRuntimeDisabled()'''+scope+''') {
    proposed=::startup::roots::evidence.decide(lpFileName,reroute.realPath(),
        reroute.parentIsVirtualDir(), [](const std::wstring& physical) {
            usvfs::FunctionGroupLock physicalOnly(usvfs::MutExHookGroup::ALL_GROUPS);
            const auto bits=::GetFileAttributesW(physical.c_str());
            return bits==INVALID_FILE_ATTRIBUTES && ::GetLastError()==ERROR_FILE_NOT_FOUND;
        });
    if (proposed==::startup::roots::Choice::missing) {
      callContext.updateLastError(ERROR_FILE_NOT_FOUND);
      return '''+result+''';
    }
  }

'''
    if physical:
        # Do not skip MO2's virtual-parent check or any of its error correction.
        # The calculation covers the raw physical lookup only.
        intro=intro[:intro.index('    if (proposed==')]+'  }\n\n'
        body=edit(body,tag,intro+tag)
        index=body.index('  res = ::'+name+'(reroute.fileName()')
        first=body.rindex('  PRE_REALCALL' if ex else '  if (reroute.wasRerouted())',0,index)
        last=body.index('  DWORD originalError = callContext.lastError();',index)
        old=body[first:last].rstrip()
        if old.count('PRE_REALCALL')!=1 or old.count('POST_REALCALL')!=1:
            raise ValueError('unexpected lookup branch')
        body=body[:first]+'''  if (proposed==::startup::roots::Choice::missing) {
    res = '''+result+''';
    callContext.updateLastError(ERROR_PATH_NOT_FOUND);
  } else {
'''+''.join('  '+line+'\n' for line in old.splitlines())+'''  }
  ::startup::roots::evidence.compare(proposed,res!='''+result+''',callContext.lastError());

'''+body[last:]
        return s[:begin]+body+s[end:]
    body=edit(body,tag,intro+tag)
    marker='  if (fixedError != originalError)\n    callContext.updateLastError(fixedError);'
    body=edit(body,marker,marker+'''
  ::startup::roots::evidence.compare(proposed,res!='''+result+''',fixedError);''')
    return s[:begin]+body+s[end:]


def install(physical=False):
    if WORK.exists():
        raise ValueError('use a new build path')
    integrated.WORK=WORK
    integrated.make()
    folder=WORK/'src/usvfs_dll'
    for f in ('Path.h','RootEvidence.h'):
        (folder/f).write_bytes((HERE/f).read_bytes())
    kernel=folder/'hooks/kernel32.cpp'
    s=pin(kernel,'E70834CE912A83C4F1B4D7FAA3AA14A19DCCED0ACA3425E56697F0492DE7349B')
    s=edit(s,'#include "../Cost.h"','#include "../Cost.h"\n#include "../RootEvidence.h"')
    kernel.write_text(patch(patch(s,True,physical),False,physical),encoding='utf8')
    report=folder/'Report.inl'
    s=pin(report,'316BD7AECF0D0BFB9055835BE2C637D55C3570AD33D3E5132DA5FE8F857185B3')
    s=edit(s,'namespace startup::catalog {',r'''#include "RootEvidence.h"
namespace startup::catalog {
inline unsigned rootMode=0;
inline void armRoots(){
    auto marker=[](LPCWSTR path) {
        const auto attr=::GetFileAttributesW(path);
        if(attr==INVALID_FILE_ATTRIBUTES){
            const auto e=::GetLastError();
            return e==ERROR_FILE_NOT_FOUND||e==ERROR_PATH_NOT_FOUND?0:-1;
        }
        return attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)?-1:1;
    };
    const auto a=marker(L"Data\\SKSE\\Plugins\\SkyrimStartupRoots.audit");
    const auto b=marker(L"Data\\SKSE\\Plugins\\SkyrimStartupRoots.fast");
    rootMode=a==1&&b==0?1u:(b==1&&a==0?2u:0u);
    if(!rootMode)return;
    usvfs::FunctionGroupLock physicalOnly(usvfs::MutExHookGroup::ALL_GROUPS);
    roots::evidence.begin(static_cast<roots::Mode>(rootMode),std::filesystem::current_path().native());
}''')
    s=edit(s,'            running().store(session);','            armRoots();\n            running().store(session);')
    s=edit(s,'    const auto pid=::GetCurrentProcessId();','''    const auto pid=::GetCurrentProcessId();
    const auto r=roots::evidence.stop();
    log->info("STARTUPROOT1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
        pid,rootMode,r.armed,r.probed,r.absent,r.changes,r.failed,r.examined,r.eligible,
        r.used,r.relative,r.checked,r.different,r.pending,r.foreign);''')
    if physical:
        s=edit(s,'std::filesystem::current_path().native());','std::filesystem::current_path().native(),true);')
        s=edit(s,'STARTUPROOT1','STARTUPRAW1')
        s=s.replace('SkyrimStartupRoots.','SkyrimStartupRaw.')
    report.write_text(s,encoding='utf-8')


if __name__=='__main__':
    if '--raw' in sys.argv[1:]:
        WORK=ROOT/'.local/raw77'
        sys.argv.remove('--raw')
        physical=True
    else:physical=False
    if sys.argv[1:]==['--verify']:
        integrated.WORK=WORK
        integrated.verify()
    elif not sys.argv[1:]:install(physical=physical)
    else:raise ValueError('arguments')
