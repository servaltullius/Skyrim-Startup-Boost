"""Provide a public folder-list entry point for an opt-in MO2 source build."""
import sys
import hashlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.earlyviews import keeparmed
from startup.traversal import prepare as api
from startup.traversal.prepare import edit

WORK=ROOT/'.local/explicitFolders140'
SOURCE='740EAD35F0EA227FC835C068F5B1EE157E9621B64FF5FAAF2CABDC8369E98E12'


def build():
    if WORK.exists():
        raise FileExistsError(WORK.name)
    keeparmed.WORK=WORK
    keeparmed.build()
    folder=WORK/'src/usvfs_dll'
    source=folder/'mo2_252_accel.cpp'
    if hashlib.sha256(source.read_bytes()).hexdigest().upper()!=SOURCE:
        raise ValueError('unknown pre-scan implementation')
    key='extern "C" DWORD WINAPI usvfsStartupInventoryV1('
    text=edit(source.read_text('utf-8'),key,'#include "PrepareFolders.inl"\n\n'+key)
    source.write_text(text,encoding='utf8')
    with (folder/'PrepareFolders.inl').open('xb') as out:
        out.write((HERE/'PrepareFolders.inl').read_bytes())
    with (folder/'startup.def').open('a',encoding='ascii') as f:
        f.write('\n    usvfsStartupPrepareFoldersV1 @120\n')


def verify():
    dll=WORK/'lib/usvfs_x64.dll'
    expected={**api.exports(),'usvfsStartupBulkV1':117,'usvfsStartupViewV2':118,
              'usvfsStartupInventoryV1':119,'usvfsStartupPrepareFoldersV1':120}
    if api.symbols(dll)!=expected:
        raise ValueError('public interface changed')
    print(hashlib.sha256(dll.read_bytes()).hexdigest().upper())


if __name__=='__main__':
    if sys.argv[1:]==['--verify']:verify()
    elif not sys.argv[1:]:build()
    else:raise ValueError('usage')
