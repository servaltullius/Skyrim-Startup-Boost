"""Run the two authenticated, unmodified local installers against a disposable instance."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.kit.manage import (access,digest,local,providers,require,rooted,settings,sha,simple,
                                write_once,VFS,VAULT)
from startup.meta.build_paired import require_matching_vfs


def unpack(z,folder):
    require(z.testzip() is None,'corrupt kit')
    for name in z.namelist():
        parts=name.split('/')
        require(all(simple(p) for p in parts),'unsafe archive name')
        dest=folder.joinpath(*parts)
        dest.parent.mkdir(parents=True,exist_ok=True)
        write_once(dest,z.read(name))


def snapshot(path,skip=()):
    return {f.relative_to(path).as_posix():sha(f) for f in path.rglob('*')
            if f.is_file() and f.relative_to(path).parts[0] not in skip}


def invoke(script,root,stage,flags=(),*,expected=0):
    run=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(script),stage,
                        '--root',str(root),*flags],capture_output=True,
                       encoding='utf8',timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
    require(run.returncode==expected,
            f'{script.name} {stage} gave {run.returncode} {run.stderr[:260]}')
    return run.stderr if expected else run.stdout


def checked_copy(src,target,expected):
    data=src.read_bytes()
    require(digest(data)==expected,'prerequisite changed '+src.name)
    target.parent.mkdir(parents=True,exist_ok=True)
    write_once(target,data)


def drill(base,report):
    base=rooted(base)
    profile,initial=settings(base)
    spec=json.loads(report.read_text(encoding='utf8'))
    require(simple(spec['archive']),'kit name')
    archive=ROOT/'dist'/spec['archive']
    require(sha(archive)==spec['sha256'],'kit digest')
    with TemporaryDirectory(prefix='sk-start-') as temp, ZipFile(archive) as z:
        folder=Path(temp).resolve()
        require(folder.as_posix().isascii() and not folder.is_relative_to(base),'private ASCII workspace')
        r=folder/'MO'
        kit=folder/'kit'
        addon=folder/'extra'
        unpack(z,kit)
        require(sha(kit/'manifest.json')==spec['manifest'],'manifest')
        m=json.loads((kit/'manifest.json').read_text('utf8'))
        with ZipFile(BytesIO(z.read('StartupCatalog.zip'))) as a:
            require_matching_vfs(z.read('payload/usvfs_x64.dll'),{k:a.read(k) for k in a.namelist()})
            unpack(a,addon)
        descriptor=json.loads((addon/'catalog.json').read_text('utf8'))
        cfg=descriptor['tested']
        has_reader='metadata.py.txt' in descriptor['files']
        require(has_reader==(addon/'metadata.py.txt').is_file(),'metadata registration')
        dep={**m['dependencies'],**m['required'],**{k:cfg[k] for k in ('CRDW.ini','CRDW.dll')}}
        stock=r/'Stock Game'
        mod=r/'mods'/'시험'
        for d in (r/'profiles'/'검증',r/'overwrite/SKSE/Plugins',r/'plugins',stock/'Data',mod):
            d.mkdir(exist_ok=True,parents=True)
        # Only the original dependencies are read. No launchable game data, mods,
        # credentials, saves or real configuration are needed by either installer.
        with access(base,False,profile):
            checked_copy(local(base,'ModOrganizer.exe'),r/'ModOrganizer.exe',m['mo2'])
            checked_copy(local(base,'Stock Game','SkyrimSE.exe'),stock/'SkyrimSE.exe',m['runtime'])
            for k,h in m['prior'].items():
                checked_copy(local(base,k),r/k,h)
            for table,dest,isroot in ((m['loader'],mod/'Root',True),(dep,mod/'SKSE/Plugins',False)):
                located=providers(base,profile,table,game_root=isroot)
                for k,h in table.items():
                    require(simple(k) and k in located,'missing '+k)
                    checked_copy(located[k],dest/k,h)
            require(settings(base)==(profile,initial),'source profile changed')
        write_once(r/'profiles/검증/modlist.txt','+시험\r\n'.encode())
        ini=('gameName=Skyrim Special Edition\r\nselected_profile=검증\r\ngamePath='+
             stock.as_posix()+'\r\nRootBuilder\\exclusions="Data,Other"\r\ncounter=7\r\n')
        write_once(r/'ModOrganizer.ini',ini.encode())
        write_once(r/'overwrite/keep.bin',b'keep')
        before=snapshot(r)
        outer=kit/'manage.py'
        extra=addon/'catalog.py'
        flags=('--mode','tested','--wait','--photos')
        msg=invoke(extra,r,'check',expected=1)
        require('usvfs_x64.dll' in msg and snapshot(r)==before,'add-on must require matching VFS')
        invoke(outer,r,'check',flags)
        invoke(outer,r,'enable',flags)
        invoke(outer,r,'verify')
        for name,record in m['payload'].items():
            dest=r/name if name in VFS else r/'overwrite/SKSE/Plugins'/name
            require(sha(dest)==record['sha'],'payload '+name)
        invoke(extra,r,'check')
        invoke(extra,r,'enable')
        invoke(extra,r,'verify')
        companion=['StartupCatalog.py']
        if has_reader:
            companion.append('StartupMetadata.py')
        else:
            require(not (r/'plugins/StartupMetadata.py').exists(),'unexpected settings reader')
        for name in companion:
            compile((r/'plugins'/name).read_bytes(),name,'exec')
        invoke(outer,r,'verify')
        invoke(extra,r,'restore')
        invoke(outer,r,'restore')
        after=snapshot(r,('StartupCatalog-Local',VAULT))
        require(before==after,'restore differed')
        invoke(outer,r,'check',flags)
        count=len(m['payload'])
    require(not folder.exists(),'sandbox cleanup')
    return dict(archive=spec['archive'],sha256=spec['sha256'],prerequisites=len(dep)+len(m['loader'])+6,
                rejected_before_main=True,main=count,add_on=companion,verified=True,
                original_files=len(after),restored=True,removed_private_copy=True,
                launched_mo2=False,launched_game=False)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('report',type=Path)
    a=p.parse_args()
    print(json.dumps(drill(a.source,a.report),indent=2))
