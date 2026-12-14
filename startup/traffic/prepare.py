"""Build an entirely private diagnostic VFS derived from the 21st paired version."""
from pathlib import Path
import sys
import hashlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.traversal import prepare, pair

WORK=ROOT/'.local/flow31'
NAME='usvfsMeasureStartupV1'
KINDS={
    'ntdll.cpp':{
        'NtOpenFile':'(OpenOptions&FILE_DIRECTORY_FILE)?K::DirOpen:K::Open',
        'NtCreateFile':'(CreateOptions&FILE_DIRECTORY_FILE)?K::DirCreate:K::Create',
        'NtQueryInformationByName':'K::Info',
        'NtQueryAttributesFile':'K::Attributes',
        'NtQueryFullAttributesFile':'K::FullAttributes',
        'NtQueryDirectoryFile':'K::Listing',
        'NtQueryDirectoryFileEx':'K::Listing',
    },
    'kernel32.cpp':{
        'FindFirstFileExW':'K::FindFirst',
        **{name+suffix:'K::'+kind for suffix in 'AW'
           for name,kind in [('GetFileAttributes','WinAttributes'),('GetFileAttributesEx','WinAttributes'),
             ('GetPrivateProfileSection','Profile'),('GetPrivateProfileString','Profile'),
             ('GetFullPathName','FullPath'),('LoadLibraryEx','LoadModule')]},
    }
}


def generate():
    if WORK.is_symlink() or WORK.resolve().parent!=(ROOT/'.local').resolve():
        raise ValueError('bad target')
    pair.WORK=prepare.WORK=WORK
    pair.make()
    base=WORK/'src/usvfs_dll'
    for inc in ('Protocol.h','VfsMeasure.h'):
        (base/inc).write_bytes((HERE/inc).read_bytes())
    spec=base/'startup.def'
    spec.write_text(spec.read_text()+'    '+NAME+' @117\n',encoding='ascii')
    for file,functions in KINDS.items():
        target=base/'hooks'/file
        s=target.read_text(encoding='utf8')
        s=prepare.edit(s,'#include "../Cost.h"','#include "../Cost.h"\n#include "../VfsMeasure.h"')
        for name,kind in functions.items():
            s=prepare.scoped(s,'WINAPI usvfs::hook_'+name+'(',kind)
            s=prepare.edit(s,'StartupCost::Scope startupTiming('+kind+');',
                'using K=::startup::traffic::Kind;\n  ::startup::traffic::Measure trafficMeter('+kind+');')
        if file=='ntdll.cpp':
            s+='\nextern "C" BOOL WINAPI '+NAME+'(::startup::traffic::Recorder* data,std::size_t size) noexcept {\n'
            s+='    return ::startup::traffic::change(data,size);\n}\n'
        target.write_text(s,encoding='utf8')
    print('Roots',WORK.name,'operations',sum(map(len,KINDS.values())))


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:
        path=WORK/'lib/usvfs_x64.dll'
        if prepare.symbols(path)!={**prepare.exports(),NAME:117}:
            raise ValueError('wrong exports')
        print('VFS',hashlib.sha256(path.read_bytes()).hexdigest().upper())
    elif not sys.argv[1:]:
        generate()
    else:
        raise SystemExit('usage: prepare.py [--verify]')
