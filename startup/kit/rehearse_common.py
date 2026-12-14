"""Exercise all common package modes on an isolated MO2 folder with just prerequisites."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import argparse,json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.kit.rehearse import unpack,snapshot,invoke,checked_copy
from startup.kit.manage import (access,settings,rooted,require,local,providers,write_once,sha,
                                json_load,simple,VFS,VAULT)


def drill(base,proof,*,clients=False):
    src=rooted(base)
    profile,initial=settings(src)
    spec=json_load(proof)
    require(simple(spec['archive']),'archive name')
    archive=ROOT/'dist'/spec['archive']
    require(sha(archive)==spec['sha256'],'archive changed')
    with TemporaryDirectory(prefix='ss-common-') as tmp,ZipFile(archive)as z:
        folder=Path(tmp).resolve()
        require(not folder.is_relative_to(src),'temporary folder')
        kit=folder/'kit'
        unpack(z,kit)
        require(sha(kit/'manifest.json')==spec['manifest'],'manifest')
        m=json_load(kit/'manifest.json')
        if clients:
            from startup.commonpack.clients import ORIGINALS
            require(set(m['dependencies'])==set(ORIGINALS.values()),'unexpected mod dependencies')
        else:
            require(not m['dependencies'],'unexpected mod dependencies')
        require(set(m['prior'])==set(VFS),'VFS')
        r=folder/'독립 환경'
        st=r/'Stock Game'
        mod=r/'mods'/'기본 파일'
        path=r/'overwrite/SKSE/Plugins'
        pf=r/'profiles'/'검증'
        for x in (path,pf,mod,st/'Data',r/'plugins'):x.mkdir(parents=True)
        with access(src,False,profile):
            checked_copy(local(src,'Stock Game','SkyrimSE.exe'),st/'SkyrimSE.exe',m['runtime'])
            checked_copy(local(src,'ModOrganizer.exe'),r/'ModOrganizer.exe',m['mo2'])
            for k,h in m['prior'].items():checked_copy(local(src,k),r/k,h)
            for table,dest,flag in [(m['required']|m['dependencies'],mod/'SKSE/Plugins',False),(m['loader'],mod/'Root',True)]:
                row=providers(src,profile,table,game_root=flag)
                for k,h in table.items():
                    require(simple(k) and k in row,'missing '+k)
                    checked_copy(row[k],dest/k,h)
            require(settings(src)==(profile,initial),'profile changed')
        write_once(pf/'modlist.txt','+기본 파일\r\n'.encode())
        text='gameName=Skyrim Special Edition\r\nselected_profile=검증\r\ngamePath='+st.as_posix()+'\r\n'
        write_once(r/'ModOrganizer.ini',text.encode())
        write_once(path/'keep.dat',b'untouched')
        script=kit/'manage.py'
        # A preexisting client of the same name must take precedence over installation.
        test=mod/'SKSE/Plugins'/'ActiveStartup.dll'
        write_once(test,b'test conflict only')
        before=snapshot(r)
        why=invoke(script,r,'check',expected=2)
        require('ActiveStartup.dll' in why and before==snapshot(r),'conflict detection')
        test.rename(folder/'simulated-conflict.bin')
        missing=[]
        if clients:
            # No installed mod files are touched. Vary just one provider at a time in the fixture.
            switch=mod/'SKSE/Plugins'/'OARStartup.fastSort'
            write_once(switch,b'preexisting switch')
            before=snapshot(r)
            why=invoke(script,r,'check',('--mode','core'),expected=2)
            require(switch.name in why and before==snapshot(r),'inactive client switch accepted')
            switch.rename(folder/'simulated-marker')
            for k in sorted(m['dependencies']):
                target=mod/'SKSE/Plugins'/k
                held=folder/k
                target.rename(held)
                for exists in (False,True):
                    if exists:write_once(target,b'wrong build')
                    before=snapshot(r)
                    why=invoke(script,r,'check',expected=2)
                    require(k in why and before==snapshot(r),'wrong or missing provider accepted')
                    invoke(script,r,'check',('--mode','core'))
                    require(before==snapshot(r),'core check changed the fixture')
                target.rename(folder/('wrong-'+k))
                held.rename(target)
                missing.append(k)
        before=snapshot(r)
        runs=[]
        modes=(('clients',31),('core',23),('vfs',4)) if clients else (('shared',23),('core',15),('vfs',4))
        for mode,n in modes:
            flags=('--mode',mode) if mode!=modes[0][0] else ()
            invoke(script,r,'check',flags)
            require(snapshot(r,(VAULT,))==before,'check wrote a file')
            invoke(script,r,'enable',flags)
            invoke(script,r,'verify')
            count=0
            for f,record in m['payload'].items():
                target=r/f if f in VFS else path/f
                use=mode==modes[0][0] or record['layer'] in ('vfs',mode)
                if use:
                    require(sha(target)==record['sha'],'payload mismatch '+f)
                    count+=1
                else:require(not target.exists(),'unselected module '+f)
            require(count==n and (r/'ModOrganizer.ini').read_bytes()==text.encode(),'wrong selection or INI')
            invoke(script,r,'restore')
            require(before==snapshot(r,(VAULT,)),'restoration')
            runs.append(dict(mode=mode,count=count,verified=True,restored=True))
    require(not folder.exists(),'private fixture remains')
    result=dict(archive=spec['archive'],sha256=spec['sha256'],runs=runs,
                prerequisites=6+len(m['required'])+len(m['loader'])+len(m['dependencies']),original_files=len(before),
                conflict_rejected=True,photos_unchanged=True,live_install=False,launched_game=False)
    if clients:result.update(missing_and_mismatch_rejected=missing,orphan_switch_rejected=True)
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('source',type=Path)
    cli.add_argument('report',type=Path)
    cli.add_argument('--clients',action='store_true')
    args=cli.parse_args()
    print(json.dumps(drill(args.source,args.report,clients=args.clients),indent=2))
