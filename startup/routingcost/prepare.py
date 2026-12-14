"""Distinguish VFS routing from physical file operations. For profiling only."""
from pathlib import Path
import hashlib
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.earlyviews import keeparmed as base
from startup.traversal.prepare import edit

WORK=ROOT/'.local/routeCost131'
PINS={'Report.inl':'AA7F9C213B2AA2A4A10EC9D0EE3815B523961E65E29695E60361B45E743D1E2C',
      'hooks/ntdll.cpp':'5FC61497634F1D853D1DC564A3F29CFE38E95EEB7C9863EDF7582BC6095394E4',
      'hooks/kernel32.cpp':'9AC44F4DC40498FE2E17F4E0FF7E99AD815B00CE0517590F5AD51678707177AE',
      'mo2_252_accel.cpp':'740EAD35F0EA227FC835C068F5B1EE157E9621B64FF5FAAF2CABDC8369E98E12'}


def include(s):
    return edit(s,'#include "../Cost.h"','#include "../Cost.h"\n#include "../RouteCost.h"')


def physical(s,fn,marker,tail):
    # Insert immediately outside the original PRE/POST pair so that all original
    # LastError handling remains in place. Prefix time excludes the telemetry.
    begin=s.index(fn)
    opening=s.index('\n{',begin)+2
    end=s.index('\n}',opening)
    part=s[opening:end]
    mid=part.index(marker)
    close=part.index('POST_REALCALL',mid)+len('POST_REALCALL')
    pos=part.rindex('PRE_REALCALL',0,mid)
    if 'if (reroute.wasRerouted())' in part[max(0,pos-44):pos]:
        pos=part.rindex('if (reroute.wasRerouted())',0,pos)
    indent=' '*(pos-part.rindex('\n',0,pos)-1)
    inside=part[:pos]+'routeCost.mark();\n'+indent+part[pos:close]+'\n'+indent+tail+part[close:]
    probe='' if fn.startswith('NTSTATUS ntdll_mess') else '\n  ::startup::route_cost::Probe routeCost;'
    return s[:opening]+'\n  namespace cost131=::startup::route_cost;'+probe+inside+s[end:]


def native(s):
    s=include(s)
    s=edit(s,'ULONG EaLength, std::wstring& listingSource)',
           'ULONG EaLength, std::wstring& listingSource, ::startup::route_cost::Probe& routeCost)')
    s=edit(s,'EaBuffer, EaLength, listingSource);','EaBuffer, EaLength, listingSource, routeCost);')
    for fn,mark,key,route,access in (
            ('NTSTATUS ntdll_mess_NtCreateFile(','res = ::NtCreateFile(FileHandle, DesiredAccess, adjustedAttributes.get()',
             'slow','rerouter.wasRerouted()','isReadOnlyOpen && originalDisposition==CreateDisposition'),
            ('NTSTATUS WINAPI usvfs::hook_NtCreateFile(','NTSTATUS res = ::NtCreateFile(FileHandle, DesiredAccess, oa,',
             'fast','fr==FastNtRerouteResult::Redirected','true')):
        tail=('if(routeCost.active)routeCost.result(cost131::fromNt(ObjectAttributes),cost131::Api::'+key+','+route+','
              +access+' && !(CreateOptions & FILE_DIRECTORY_FILE),cost131::fromCode(unsigned(res)));')
        s=physical(s,fn,mark,tail)
    return s


def win(s):
    s=include(s)
    for fn,mark,key,success,access in (
            ('WINAPI usvfs::hook_GetFileAttributesExW(','res = ::GetFileAttributesExW(reroute.fileName(),',
             'attributeEx','res!=FALSE','fInfoLevelId==GetFileExInfoStandard && lpFileInformation'),
            ('WINAPI usvfs::hook_GetFileAttributesW(','res = ::GetFileAttributesW(reroute.fileName());',
             'attribute','res!=INVALID_FILE_ATTRIBUTES','true')):
        tail=('if(routeCost.active)routeCost.result(reroute.realPath(),cost131::Api::'+key+',reroute.wasRerouted(),'
              +access+',cost131::fromWin('+success+',callContext.lastError()));')
        s=physical(s,fn,mark,tail)
    return s


def launch(s):
    s=edit(s,'#include "inventory104/Watch.h"','#include "inventory104/Watch.h"\n#include "RouteCost.h"')
    needle='    installReShadePebFastCheck();'
    return edit(s,needle,needle+'\n    try{::startup::route_cost::audit.begin(exePath.parent_path().native());}catch(...){}')


def report(s):
    s=edit(s,'#include "Storage.h"','#include "Storage.h"\n#include "RouteCost.h"')
    for before,after in [('            beginStorage();','            ::startup::route_cost::audit.stage(1);'),
                         ('    const auto pid=::GetCurrentProcessId();','    ::startup::route_cost::audit.finish(*log,pid);')]:
        s=edit(s,before,before+'\n'+after)
    return edit(s,'        if(stage)return TRUE;','        if(stage){::startup::route_cost::audit.stage(stage);return TRUE;}')


def build():
    base.WORK=WORK
    base.build()
    folder=WORK/'src/usvfs_dll'
    for name,patch in [('hooks/kernel32.cpp',win),('hooks/ntdll.cpp',native),
                       ('Report.inl',report),('mo2_252_accel.cpp',launch)]:
        path=folder/name
        if hashlib.sha256(path.read_bytes()).hexdigest().upper()!=PINS[name]:raise ValueError('changed '+name)
        path.write_text(patch(path.read_text('utf8')),encoding='utf8')
    headers(folder)


def headers(folder):
    text=(HERE.parent/'fileclasses/FileClasses.h').read_text('utf8')
    marker='constexpr U key('
    if text.count(marker)!=1:raise ValueError('classification helpers changed')
    core=text[:text.index(marker)]+'} // namespace startup::fileclasses\n'
    (folder/'FileClasses.h').write_text(core,encoding='utf8')
    (folder/'RouteCost.h').write_bytes((HERE/'RouteCost.h').read_bytes())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        base.WORK=WORK
        base.verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
