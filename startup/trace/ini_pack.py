"""Local, tested AE 1170 build only. Never deploy or enable it automatically."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT=Path(__file__).resolve().parents[2]
REPORT=ROOT/'verification/pred3d'
TARGET='SKSE/Plugins/SkyrimLoadTrace.dll'
DOCS='Docs/StartupIniTest/'


def sha(data):
    return hashlib.sha256(data).hexdigest().upper()


def archive(items):
    out=io.BytesIO()
    with ZipFile(out,'w') as z:
        for name,data in sorted(items.items()):
            z.writestr(ZipInfo(name),data,compress_type=ZIP_DEFLATED)
    return out.getvalue()


def package(cl):
    from ini_compare import compare,summary
    run=ROOT/'.local/preD3DTrial'
    live=compare([summary(run/v) for v in ('audit1','fast1','fast2','audit2')])
    if live!=json.loads((REPORT/'comparison.json').read_text(encoding='utf-8')):
        raise ValueError('Report does not match raw runs')
    dll=(ROOT/'build/windows/x64/releasedbg/SkyrimLoadTraceIniFast.dll').read_bytes()
    digest=sha(dll)
    if not all(v['trace']==digest and v['main_menu'] for v in live['runs'][1:3]):
        raise ValueError('Unexpected binary')
    if not live['runs'][2]['save_checked'] or min(live['seconds']['data_s']['pairs_saved'])<=0:
        raise ValueError('Missing gameplay check or inconsistent local speedup')
    def git(*args):
        return subprocess.check_output(['git','-C',cl,*args])
    revision=git('rev-parse','HEAD').decode().strip()
    if git('status','--porcelain','--untracked-files=no').strip():
        raise ValueError('Local dependency changes')
    files={TARGET:dll,DOCS+'README.txt':(ROOT/'startup/trace/INI_TEST.md').read_bytes()}
    for name in ('COPYING.txt','EXCEPTIONS.md','licenses/LICENSE-MIT.txt','licenses/LICENSE-hde64.txt'):
        files[DOCS+name]=(cl/name).read_bytes()
    for dep in ('directxmath','directxtk','spdlog'):
        notice=ROOT/'.local/cno/vcpkg_installed/x64-windows-static-md/share'/dep/'copyright'
        files[DOCS+'licenses/'+dep+'.txt']=notice.read_bytes()
    source={s:(ROOT/s).read_bytes() for s in (
        'startup/trace/IniTrial.cpp','startup/trace/IniMiss.h','startup/trace/build-msvc.ps1',
        'startup/trace/INI_TEST.md','tests/IniMiss.cpp','src/PCH.h')}
    source['lib/commonlibsse-ng.zip']=git('archive','--format=zip',revision,'--',
        'COPYING.txt','EXCEPTIONS.md','README.md','licenses','include','src','cmake','res',
        'xmake.lua','CMakeLists.txt','vcpkg.json','vcpkg-configuration.json')
    source['xmake.lua']=(ROOT/'xmake.lua').read_bytes().split(b'target("SkyrimFastCRC")')[0]+(
        b'target("SkyrimLoadTrace")\n    set_kind("shared")\n    add_deps("commonlibsse-ng")\n'
        b'    add_includedirs("src")\n    add_defines("NOMINMAX", "WIN32_LEAN_AND_MEAN", "INI_FAST=1")\n'
        b'    add_files("startup/trace/IniTrial.cpp")\n')
    files[DOCS+'source.zip']=archive(source)
    files[DOCS+'version.txt']=f"CommonLibSSE-NG {revision}\nDLL SHA256 {digest}\n".encode()
    filename=f'Startup-Ini-Test-1.6.1170-{digest[:8]}-MO2.zip'
    path=ROOT/'dist'/filename
    data=archive(files)
    if path.exists() and path.read_bytes()!=data:
        raise ValueError('Different package already present')
    if not path.exists():
        path.write_bytes(data)
    with ZipFile(path) as z:
        if z.testzip() or set(z.namelist())!=set(files) or z.read(TARGET)!=dll:
            raise ValueError('Package mismatch')
        with ZipFile(io.BytesIO(z.read(DOCS+'source.zip'))) as src:
            if src.testzip() or src.read('startup/trace/IniTrial.cpp')!=source['startup/trace/IniTrial.cpp']:
                raise ValueError('Source mismatch')
            with ZipFile(io.BytesIO(src.read('lib/commonlibsse-ng.zip'))) as dep:
                if dep.testzip():
                    raise ValueError('Invalid dependency archive')
    result=dict(archive=filename,sha256=sha(data),dll=digest,commonlib=revision,files=sorted(files))
    (REPORT/'package.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('commonlib',type=Path)
    print(package(cli.parse_args().commonlib))

