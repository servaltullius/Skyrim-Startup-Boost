"""Assemble only the updated x64 file plus corresponding sources and licenses."""
from pathlib import Path
import json
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from prepare_lookup import prepare, HERE, ROOT, SOURCE
from package import digest, interface

EVIDENCE=ROOT/'verification/lookup'


def write(original):
    prepare()
    base=json.loads((ROOT/'verification/mo2/package.json').read_text(encoding='utf8'))
    dll=SOURCE/'lib/usvfs_x64.dll'
    if digest(original.read_bytes())!=base['original'] or interface(original)!=interface(dll):
        raise ValueError('Wrong reference or x64 interface mismatch')
    sha=digest(dll.read_bytes())
    target=ROOT/'dist'/f'USVFS-Lookup-tkl.2-x64-manual-{sha[:8]}.zip'
    files={'manual/usvfs_x64.dll':dll.read_bytes(),'README.md':(HERE/'README.md').read_bytes()}
    with ZipFile(ROOT/'dist'/base['archive']) as z:
        for key in z.namelist():
            if key.startswith('source/usvfs/'):
                files[key]=(SOURCE/key[len('source/usvfs/'):]).read_bytes()
            elif key in ('source/startup/mo2/Replay.cpp','LICENSE') or key.startswith('licenses/'):
                files[key]=z.read(key)
    files['source/startup/lookup/Lookup.cpp']=(HERE/'Lookup.cpp').read_bytes()
    files['source/startup/lookup/measure.py']=(HERE/'measure.py').read_bytes()
    for p in (ROOT/'.local/lookupBuild/vcpkg_installed/x64-windows-static-md/share').glob('*/copyright'):
        files['licenses/'+p.parent.name+'/copyright']=p.read_bytes()
    if not target.exists():
        with ZipFile(target,'x') as z:
            for name,data in sorted(files.items()):
                z.writestr(ZipInfo(name,(2026,12,12,0,0,0)),data,compress_type=ZIP_DEFLATED)
    with ZipFile(target) as z:
        if (z.testzip() or sorted(z.namelist())!=sorted(files)
                or any(z.read(name)!=data for name,data in files.items())):
            raise ValueError('Unexpected ZIP contents')
    info=dict(archive=target.name,sha256=digest(target.read_bytes()),x64=sha,
              upstream=base['upstream'],original=base['original'],entries=len(files),
              exports=len(interface(dll)[0]),same_dll_dependencies=True,all_bytes_verified=True)
    EVIDENCE.mkdir(exist_ok=True,parents=True)
    (EVIDENCE/'package.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf8')
    print(info)


if __name__=='__main__':
    import sys
    write(Path(sys.argv[1]))
