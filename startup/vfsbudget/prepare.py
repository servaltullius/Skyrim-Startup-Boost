"""Observe startup file calls in an isolated, separately built USVFS tree."""
from pathlib import Path
from hashlib import sha256
import re
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.filecost.prepare import INSTRUMENTED,KINDS
from startup.scratchio import prepare as scratch
from startup.traversal.prepare import edit

WORK=ROOT/'.local/budget88'
PINS={'fast_runtime.h':'1E1229745638FA1C9F291E4D42A32C38566C7E6B08C487F355E08649DE76664A',
      'hooks/kernel32.cpp':'E70834CE912A83C4F1B4D7FAA3AA14A19DCCED0ACA3425E56697F0492DE7349B',
      'hooks/ntdll.cpp':'5FC61497634F1D853D1DC564A3F29CFE38E95EEB7C9863EDF7582BC6095394E4',
      'Report.inl':'0E9D58EAF0C329C5A4A2E1412938C97F4D11761B767380A4BDF379E6DDD912E2'}


def insert(s,name,kind):
    sig='WINAPI usvfs::hook_'+name+'('
    if s.count(sig)!=1:raise ValueError(name)
    pos=s.index('\n{',s.index(sig))+2
    body='\n  using K=::startup::budget::Kind;\n  ::startup::budget::Scope measureRequest('+kind+');'
    start=pos
    if name in INSTRUMENTED:
        end=s.index('\n}',pos)
        original=s[pos:end]
        if any(k in original for k in ('__try','_ReturnAddress','\n{','__FUNCTION__','__func__')):
            raise ValueError('body changed '+name)
        result,check=INSTRUMENTED[name]
        body+='\n  const auto value=[&]() -> '+result+' {'+original+'\n  }();\n  '+check.replace('meter.','measureRequest.')+'\n  return value;'
        pos=end
    return s[:start]+body+s[pos:]


def instrument_pairs(s):
    # PRE_REALCALL may be the only statement in an if without braces.
    # Keep both the meter and the call-context operation in that branch.
    for flag,pair in [('PRE_REALCALL','::startup::budget::realBegin(); PRE_REALCALL'),
                      ('POST_REALCALL','POST_REALCALL ::startup::budget::realEnd();')]:
        s,n=re.subn(r'(?m)^([ \t]*)'+flag+r'[ \t]*;?[ \t]*$',r'\g<1>{ '+pair+' }',s)
        if not n:raise ValueError('no '+flag)
    return s


def details(s,file):
    if file=='kernel32.cpp':
        for api,kind in [('GetFileAttributesA','AnsiAttributes'),
                         ('GetFileAttributesExA','AnsiExtended'),
                         ('GetFileAttributesExW','WideExtended'),
                         ('GetFileAttributesW','WinAttributes')]:
            first=s.index(' WINAPI usvfs::hook_'+api+'(')
            last=s.index('\n}',first)
            b=s[first:last]
            b=edit(b,'measureRequest(K::WinAttributes);','measureRequest(K::'+kind+');')
            early='    res = '+api+'(lpFileName'
            b=edit(b,early,'    ::startup::budget::bypassed();\n'+early)
            if api.endswith('W'):
                line='    if (!reroute.wasRerouted() && !reroute.realPathUtf8().empty()) {'
                b=edit(b,line,'    if(reroute.wasRerouted()) ::startup::budget::recordTarget(reroute.realPathUtf8());\n'+line)
            if api=='GetFileAttributesW':
                # The context action remains conditional and the call remains
                # unconditional. Native measurement also covers a real miss.
                b=edit(b,'''  if (reroute.wasRerouted())
    { ::startup::budget::realBegin(); PRE_REALCALL }
  res = ::GetFileAttributesW(reroute.fileName());''','''  if (reroute.wasRerouted()) {
    PRE_REALCALL
  }
  ::startup::budget::realBegin();
  res = ::GetFileAttributesW(reroute.fileName());''')
            s=s[:first]+b+s[last:]
    elif file=='ntdll.cpp':
        line='      return FastNtRerouteResult::Redirected;'
        s=edit(s,line,'      ::startup::budget::recordTarget(lookupPath);\n'+line)
        line='    if (shouldRunCreate && isReadOnlyOpen && !rerouter.wasRerouted() &&'
        s=edit(s,line,'    if(shouldRunCreate && isReadOnlyOpen && rerouter.wasRerouted())\n        ::startup::budget::recordTarget(rerouter.realPathUtf8());\n'+line)
    return s


def build():
    if WORK.exists() or WORK.is_symlink():raise ValueError('separate build required')
    scratch.WORK=WORK
    scratch.install()
    folder=WORK/'src/usvfs_dll'
    for name,h in PINS.items():
        if sha256((folder/name).read_bytes()).hexdigest().upper()!=h:raise ValueError('drift '+name)
    (folder/'IOBudget.h').write_bytes((HERE/'Measure.h').read_bytes())
    f=folder/'fast_runtime.h'
    s=edit(f.read_text('utf8'),'#include "hookcallcontext.h"','#include "hookcallcontext.h"\n#include "IOBudget.h"')
    first=s.index('  {',s.index('  bool isKnownAbsent('))+3
    last=s.index('\n  }',first)
    old=s[first:last]
    if 'ensureInitialized(ctx);' not in old or 'return true;' not in old:raise ValueError('decision')
    s=s[:first]+'''
    const auto absent=[&]() -> bool {'''+old+'''
    }();
    ::startup::budget::observe(canonicalPathUtf8,absent);
    return absent;'''+s[last:]
    f.write_text(s,encoding='utf8')
    for file,apis in KINDS.items():
        f=folder/'hooks'/file
        s=f.read_text('utf8')
        s=edit(s,'#include "../Cost.h"','#include "../Cost.h"\n#include "../IOBudget.h"')
        for name,kind in apis.items():s=insert(s,name,kind)
        s=details(instrument_pairs(s),file)
        f.write_text(s,encoding='utf8')
    f=folder/'Report.inl'
    s=edit(f.read_text('utf8'),'#include "Storage.h"','#include "Storage.h"\n#include "IOBudget.h"')
    s=edit(s,'            beginStorage();','''            beginStorage();
            if(!::startup::budget::meter.begin(std::filesystem::current_path().native()))return FALSE;''')
    s=edit(s,'        if(stage)return TRUE;', '''        if(stage){
            ::startup::budget::meter.signal(stage);
            return TRUE;
        }''')
    s=edit(s,'    const auto pid=::GetCurrentProcessId();','''    const auto pid=::GetCurrentProcessId();
    ::startup::budget::emit(log,pid);''')
    f.write_text(s,encoding='utf8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        scratch.integrated.WORK=WORK
        scratch.integrated.verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
