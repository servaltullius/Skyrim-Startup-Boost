"""Diagnostic USVFS variant for one startup. No change to routing or lookup results."""
from pathlib import Path
from hashlib import sha256
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal.prepare import edit
from startup.shareddirs import prepare as base
from startup.filecost.prepare import INSTRUMENTED, KINDS

WORK=ROOT/'.local/fileClasses127'
PINS={
    'hooks/kernel32.cpp':'9AC44F4DC40498FE2E17F4E0FF7E99AD815B00CE0517590F5AD51678707177AE',
    'hooks/ntdll.cpp':'5FC61497634F1D853D1DC564A3F29CFE38E95EEB7C9863EDF7582BC6095394E4',
    'Report.inl':'F9C281B982994AC2092052ABC5B1FE3987648D7D676FE9CC1A84A3178A6AC91E',
    'mo2_252_accel.cpp':'4DEF526CD381B12AA7C38D8EDD2AAFB4E1B0553D8FCF0C7C3DB127FD05AA1269',
}
CATEGORIES={'Info':'ByName','Attributes':'Basic','Listing':'Directory','FullAttributes':'Full',
            'FindFirst':'Find','WinAttributes':'Attributes','LoadModule':'Load'}


def insert(source, name, kind):
    start='WINAPI usvfs::hook_'+name+'('
    if source.count(start)!=1:raise ValueError(name)
    first=source.index('\n{',source.index(start))+2
    end=source.index('\n}',first)
    native=name.startswith('Nt')
    if kind.startswith('K::'):
        kind='K::'+CATEGORIES.get(kind[3:],kind[3:])
    if name.startswith('GetFileAttributesEx'):kind='K::AttributeEx'
    if name=='NtClose' or name.startswith('NtQueryDirectory'):
        selector='fc::Name{}'
    elif native:selector='fc::ntName(ObjectAttributes)'
    else:selector='fc::name(lpFileName)'
    body=source[first:end]
    extra='\n  namespace fc=::startup::fileclasses;\n  using K=fc::Operation;'
    extra+='\n  fc::Scope measureRequest('+str(native).lower()+','+kind+',[&]() noexcept {return '+selector+';});'
    if name in INSTRUMENTED:
        if any(x in body for x in ('__try','_ReturnAddress','\n{','__FUNCTION__','__func__')):
            raise ValueError('body changed '+name)
        result,code=INSTRUMENTED[name]
        body='\n  const auto value=[&]() -> '+result+' {'+body+'\n  }();\n  '+code.replace('meter.','measureRequest.')+'\n  return value;'
    return source[:first]+extra+body+source[end:]


def build():
    base.WORK=WORK
    base.build()
    folder=WORK/'src/usvfs_dll'
    for f,pin in PINS.items():
        if sha256((folder/f).read_bytes()).hexdigest().upper()!=pin:raise ValueError('source changed '+f)
    (folder/'FileClasses.h').write_bytes((HERE/'FileClasses.h').read_bytes())
    for name,apis in KINDS.items():
        f=folder/'hooks'/name
        source=edit(f.read_text('utf8'),'#include "../Cost.h"','#include "../Cost.h"\n#include "../FileClasses.h"')
        for fn,kind in apis.items():source=insert(source,fn,kind)
        if name=='ntdll.cpp':source=insert(source,'NtClose','K::Close')
        f.write_text(source,encoding='utf8')
    accel=folder/'mo2_252_accel.cpp'
    source=edit(accel.read_text('utf8'),'#include "inventory104/Watch.h"',
                '#include "inventory104/Watch.h"\n#include "FileClasses.h"')
    needle='  if (_wcsicmp(exePath.filename().c_str(), L"SkyrimSE.exe") == 0) {\n    installReShadePebFastCheck();'
    source=edit(source,needle,needle+'\n    ::startup::fileclasses::survey.begin();')
    accel.write_text(source,encoding='utf8')
    f=folder/'Report.inl'
    source=edit(f.read_text('utf8'),'#include "Storage.h"','#include "Storage.h"\n#include "FileClasses.h"')
    for needle,value in [('            beginStorage();','            ::startup::fileclasses::survey.signal(1);'),
                         ('    const auto pid=::GetCurrentProcessId();','    ::startup::fileclasses::finish(*log,pid);')]:
        source=edit(source,needle,needle+'\n'+value)
    source=edit(source,'        if(stage)return TRUE;',
                '        if(stage){::startup::fileclasses::survey.signal(stage);return TRUE;}')
    f.write_text(source,encoding='utf8')


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        base.WORK=WORK
        base.verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
