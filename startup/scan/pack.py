"""Only the validated scan3 pair, with separate MO2 and SKSE install locations."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from io import BytesIO
import json
import pefile
from pairs import matched

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REPORT=ROOT/'verification/scan'
TRIAL=ROOT/'.local/dirScanTrial'
SRC=ROOT/'.local/usvfsScan'
MOD='StartupScan-SKSE-MO2.zip'
VFS='manual/usvfs_x64.dll'
PLUGIN='SKSE/Plugins/SkyrimLoadTrace.dll'


def digest(data):
    return sha256(data).hexdigest().upper()


def interface(dll):
    with pefile.PE(data=dll,fast_load=True) as pe:
        pe.parse_data_directories(directories=[0,1])
        if pe.FILE_HEADER.Machine!=0x8664:
            raise ValueError('Wrong machine type')
        return ({item.name:item.ordinal for item in pe.DIRECTORY_ENTRY_EXPORT.symbols},
                {dep.dll.lower() for dep in pe.DIRECTORY_ENTRY_IMPORT})


def verify(vfs,original):
    a,imports=interface(original)
    b,dependencies=interface(vfs)
    extras={b'usvfsBeginStartupScanV1',b'usvfsEndStartupScanV1'}
    if a.items()-b.items() or b.keys()-a.keys()!=extras or dependencies!=imports:
        raise ValueError('Existing export or library mismatch')
    return len(a)


def zip_bytes(entries):
    output=BytesIO()
    with ZipFile(output,'w') as z:
        for name,body in sorted(entries.items()):
            if '..' in Path(name).parts or Path(name).is_absolute():
                raise ValueError(name)
            z.writestr(ZipInfo(name),body,compress_type=ZIP_DEFLATED)
    return output.getvalue()


def pinned(folder):
    info=json.loads((ROOT/'verification'/folder/'package.json').read_text(encoding='utf-8'))
    data=(ROOT/'dist'/info['archive']).read_bytes()
    if digest(data)!=info['sha256']:
        raise ValueError('Changed local source archive')
    return ZipFile(BytesIO(data)),info


def parts():
    old,ref=pinned('lookup')
    original=(TRIAL/'original-copy.dll').read_bytes()
    if digest(original)!=ref['original']:
        raise ValueError('Wrong installed baseline')
    vfs=(ROOT/'.local/scan-3.dll').read_bytes()
    plugin=(ROOT/'build/windows/x64/releasedbg/SkyrimLoadTraceScan.dll').read_bytes()
    n=verify(vfs,original)
    if (SRC/'lib/usvfs_x64.dll').read_bytes()!=vfs:
        raise ValueError('Last built version is not scan3')
    entries={VFS:vfs,MOD:zip_bytes({PLUGIN:plugin}),'README.md':(HERE/'README.md').read_bytes()}
    with old:
        for name in old.namelist():
            if name.startswith('source/usvfs/') and not name.endswith('/'):
                entries[name]=(SRC/name[len('source/usvfs/'):]).read_bytes()
            elif name.startswith('licenses/') or name=='LICENSE':
                entries[name]=old.read(name)
    for rel in ('ScanStats.inl','ScanStats.h','SameDirectory.h','scan.def'):
        body=(SRC/'src/usvfs_dll'/rel).read_bytes()
        if body!=(HERE/rel).read_bytes():
            raise ValueError('Different source files')
        entries['source/usvfs/src/usvfs_dll/'+rel]=body
    if b'#define SCAN_MODE 3' not in entries['source/usvfs/src/usvfs_dll/hooks/directory_scan.cpp']:
        raise ValueError('Incorrect generated source')
    for rel in ('pairs.py','prepare.py','variant.py','build.ps1','summary.py','pack.py','ScanTrial.cpp',
                'ScanSession.h','ScanStats.h','ScanStats.inl','SameDirectory.h','scan.def'):
        entries['source/startup/scan/'+rel]=(HERE/rel).read_bytes()
    for rel in ('src/PCH.h','tests/ScanDirectory.cpp','tests/test_scan.py','startup/early.py',
                'startup/profile_start.py','startup/stages.py','startup/mo2/compare.py',
                'startup/trace/build-msvc.ps1'):
        entries['source/'+rel]=(ROOT/rel).read_bytes()
    ini,lib=pinned('pred3d')
    with ini:
        for name in ini.namelist():
            if name.startswith('Docs/StartupIniTest/') and name.endswith(('COPYING.txt','EXCEPTIONS.md','LICENSE-MIT.txt','LICENSE-hde64.txt','directxmath.txt','directxtk.txt','spdlog.txt')):
                entries['licenses/skse/'+name.split('/')[-1]]=ini.read(name)
        with ZipFile(BytesIO(ini.read('Docs/StartupIniTest/source.zip'))) as src:
            entries['source/lib/commonlibsse-ng.zip']=src.read('lib/commonlibsse-ng.zip')
    entries['source/versions.txt']=('CommonLibSSE-NG '+lib['commonlib']+'\nUSVFS '+ref['upstream']+'\n').encode()
    return entries,dict(original=digest(original),x64=digest(vfs),skse=digest(plugin),
                        preserved_exports=n,extra_diagnostics=2,same_imported_dll_set=True)


def build():
    entries,meta=parts()
    result=matched(TRIAL)
    if result['runs']!=json.loads((REPORT/'comparison.json').read_text(encoding='utf-8'))['runs']:
        raise ValueError('Different reports')
    a,_,b,c,d,e=result['runs']
    if (c['mode']!=3 or c['usvfs_hash']!=meta['x64'] or c['config']['trace']!=meta['skse']
            or not c['save'] or not c['total']['primes'] or
            c['total']['primes']!=b['total']['primes'] or
            e['ms']['listing_ms']>=d['ms']['listing_ms'] or c['ms']['listing_ms']>=a['ms']['listing_ms']
            or c['total']['primes']!=e['total']['primes']):
        raise ValueError('Unverified or inconsistent runtime results')
    for f,key in [('stable1-old.dll','x64'),('tested.dll','x64'),('before.dll','skse')]:
        if digest((TRIAL/f).read_bytes())!=meta[key]:
            raise ValueError('Local test files differ')
    data=zip_bytes(entries)
    name=f"Startup-Scan3-x64-Manual-{meta['x64'][:8]}.zip"
    path=ROOT/'dist'/name
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(data)
    if path.read_bytes()!=data:
        raise ValueError('Different package already present')
    with ZipFile(path) as z:
        if z.testzip() or z.read(VFS)!=entries[VFS] or set(z.namelist())!=set(entries):
            raise ValueError('Broken package')
        with ZipFile(BytesIO(z.read(MOD))) as inner:
            if inner.namelist()!=[PLUGIN] or digest(inner.read(PLUGIN))!=meta['skse']:
                raise ValueError('Wrong nested mod')
    meta.update(archive=name,sha256=digest(data),entries=len(entries))
    (REPORT/'package.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    return meta


if __name__=='__main__':
    print(build())

