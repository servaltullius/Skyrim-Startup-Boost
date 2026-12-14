"""Build only the local transformation tool. Never bundle the user's installation."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from io import BytesIO
import json,os,shutil,subprocess,sys

from startup.moactivity import install
from startup.moactivity.verify import verify, ROOT
from startup.walkcache.build_addon import archive, commands
from startup.kit.manage import digest,require,write_once,sha,json_load

HERE=Path(__file__).resolve().parent
OUT=ROOT/'verification/moactivity'
TRIAL=ROOT/'.local/attemptRootsTrial'


def manager():
    core=(ROOT/'startup/kit/manage.py').read_text('utf8')
    common=(core[:core.index('HERE=')]+core[core.index('LOCK_HASH='):core.index('# In the standalone')]
            +core[core.index('def require('):core.index('def photo_line(')]
            +core[core.index('def ensure_idle('):core.index('def settings(')])
    src=(HERE/'install.py').read_text('utf8')
    helper=(HERE/'provider.py').read_text('utf8')
    require(src.count('HELPER=None')==1,'installer template')
    code=common+src[src.index('ORIGINAL='):].replace('HELPER=None','HELPER='+ascii(helper))
    require('from startup.' not in code and 'state/attempts' not in code,'dependencies')
    compile(code,'rootfolders.py','exec')
    return code.encode('utf8')


def content(readme):
    data={'rootfolders.py':manager(),'README.md':readme.encode('utf-8-sig')}
    data.update({name:script.replace(b'catalog.py',b'rootfolders.py') for name,script in commands()})
    return data


def exercise(raw,exe,source):
    # Separate copy of the actual pair. Only our local manager runs.
    with TemporaryDirectory(dir=ROOT/'.local') as scratch:
        root=Path(scratch)/'테스트 폴더'
        target=root.joinpath(*install.TREE)
        target.parent.mkdir(parents=True)
        shutil.copy2(exe,root/'ModOrganizer.exe')
        shutil.copy2(source,target)
        path=Path(scratch)/'rootfolders.py'
        with ZipFile(BytesIO(raw)) as z:
            require(z.read(path.name)==manager(),'unexpected script')
            write_once(path,z.read(path.name))
        def run(mode):
            proc=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(path),mode,'--root',str(root)],
               capture_output=True,text=True,encoding='utf8',timeout=30)
            require(proc.returncode==0,proc.stderr)
            return sha(target)
        before=target.stat().st_mtime_ns
        orig=sha(target)
        expected=digest(install.transform(target.read_bytes()))
        require(run('check')==orig and not (root/install.BACKUP).exists(),'read-only check')
        require(run('enable')==run('verify')==run('enable')==expected,'installation')
        require(sha(root/install.BACKUP/'rootbuilder_paths.py.original')==orig,'backup')
        require(run('restore')==run('restore')==orig and target.stat().st_mtime_ns==before,'restore')
        return dict(original=orig,optimized=expected,restored=True,timestamp=True,repeated_operations=True)


def build():
    verify(TRIAL,OUT)
    doc=json_load(OUT/'comparison.json')
    timing=doc['effect']['ready']
    require(timing['delta']<0 and len(timing['paired_delta'])==3 and
            sum(x<0 for x in timing['paired_delta'])>=2,'need evidence of improvement')
    readme=(HERE/'README.md').read_text('utf8')
    raw=archive(content(readme.format(control=timing['control_mean'],fast=timing['fast_mean'],
                         best=min(timing['fast']),gain=-timing['delta'])))
    rehearsal=exercise(raw,ROOT/'.local/moSymbols135/ModOrganizer.exe',TRIAL/'participant'/install.TREE[-1])
    pin=digest(raw)
    path=ROOT/'dist'/('SkyrimStartup-RootFolders-135-'+pin[:10]+'.zip')
    check=dict(archive=path.name,sha256=pin,size=len(raw),exercise=rehearsal)
    for dst,value in [(path,raw),(OUT/'package.json',(json.dumps(check,indent=2)+'\n').encode())]:
        if not dst.exists():write_once(dst,value)
        require(dst.read_bytes()==value,'unexpected existing artifact')
    print(check)


if __name__=='__main__':build()
