"""Local kit adding StartupD3DCache.dll to the measured common + 3-framework setup."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from io import BytesIO
import argparse, json, os, statistics, sys
ROOT=Path(__file__).resolve().parents[2]
if not __package__ and sys.path and Path(sys.path[0]).resolve()==Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0,str(ROOT))
from startup.commonpack.clients import GROUPS,ORIGINALS
from startup.kit.clients import contents as base_clients_contents
from startup.kit.manage import (access,digest,json_load,local,providers,require,rooted,settings,
                                sha,simple,write_once,VAULT,VFS)
from startup.kit.portability import rules
from startup.kit.rehearse import checked_copy,invoke,snapshot,unpack
from startup.walkcache.build_addon import archive

DIST=ROOT/'dist'
DIRECT=ROOT/'verification/shaderCache'
PAIRS_STAGE=ROOT/'.local/shaderPairs2Trial'
COMMIT_STAGE=ROOT/'.local/shaderCommitTrial'
D3D_NAME='StartupD3DCache.dll'
D3D_SHA='B404E2730F9364FF3F6D0AE4555C54EA3FAC9BF011F981E81E349696D684A2E5'
MINHOOK_LICENSE_KEY='licenses/skse/minhook-LICENSE.txt'
MINHOOK_LICENSE_SHA='D5C2224982B0B95A16B098A561335FA93F3EAF4D0AA964B7843EDB986DF78DC8'
SHADER_SOURCES=('BlobStore.h','CompileCache.h','StartupCompilers.h','StartupD3DCache.cpp')


def _build_roots():
    roots=[]
    env_root=os.environ.get('SKYRIM_BUILD_ROOT')
    if env_root:roots.append(Path(env_root)/'SkyrimStartup'/'native')
    default_shared=Path('G:/skyrim-build/SkyrimStartup/native')
    if default_shared.is_dir():roots.append(default_shared)
    roots.append(ROOT/'build')
    return roots


def load_d3d_binary():
    candidates=[r/'windows/x64/releasedbg'/D3D_NAME for r in _build_roots()]
    candidates.append(COMMIT_STAGE/D3D_NAME)
    candidates.append(PAIRS_STAGE/D3D_NAME)
    for p in candidates:
        if p.is_file():
            blob=p.read_bytes()
            if digest(blob)==D3D_SHA:
                return blob
    proof=DIRECT/'package.json'
    if proof.is_file():
        zpath=DIST/json_load(proof)['archive']
        if zpath.is_file():
            with ZipFile(zpath) as z:
                blob=z.read('payload/'+D3D_NAME)
                if digest(blob)==D3D_SHA:
                    return blob
    raise FileNotFoundError(f'Verified {D3D_NAME} ({D3D_SHA}) not found')


def load_minhook_license():
    for r in _build_roots():
        gens=r/'.gens/commonlibsse-ng/windows/x64/releasedbg'
        if gens.is_dir():
            for p in gens.rglob('LICENSE.txt'):
                if 'minhook' in str(p).lower():
                    blob=p.read_bytes()
                    if digest(blob)==MINHOOK_LICENSE_SHA:
                        return blob
    proof=DIRECT/'package.json'
    if proof.is_file():
        zpath=DIST/json_load(proof)['archive']
        if zpath.is_file():
            with ZipFile(zpath) as z:
                blob=z.read(MINHOOK_LICENSE_KEY)
                if digest(blob)==MINHOOK_LICENSE_SHA:
                    return blob
    raise FileNotFoundError(f'Verified MinHook LICENSE ({MINHOOK_LICENSE_SHA}) not found')


def extend_manifest(base_meta):
    require(D3D_NAME not in base_meta['payload'],'already contains StartupD3DCache')
    require(len(base_meta['payload'])==31,'expected 31-file 145 client manifest')
    data=json.loads(json.dumps(base_meta))
    data['blocked']=sorted(set(data['blocked'])-{D3D_NAME})
    data['payload'][D3D_NAME]=dict(layer='core',sha=D3D_SHA)
    deps,blocked=rules(data)
    require(set(data['dependencies'])==set(ORIGINALS.values()) and len(data['dependencies'])==3,'dependencies')
    require(set(data['blocked']).isdisjoint(data['payload']),'manifest blocked overlaps payload')
    require(D3D_NAME in blocked and D3D_NAME not in deps,'d3d rule placement')
    require(len(data['payload'])==32,'expected 32 payload entries')
    return data


def contents():
    files=dict(base_clients_contents())
    old_raw=files['manifest.json']
    old_meta=json.loads(old_raw)
    new_meta=extend_manifest(old_meta)
    d3d_bytes=load_d3d_binary()
    mh_license=load_minhook_license()
    files['payload/'+D3D_NAME]=d3d_bytes
    files[MINHOOK_LICENSE_KEY]=mh_license
    for name in SHADER_SOURCES:
        src=ROOT/'startup/shaders'/name
        require(src.is_file(),'missing shader source '+name)
        files['source/shaders/'+name]=src.read_bytes()
    new_raw=(json.dumps(new_meta,sort_keys=True,indent=2)+'\n').encode('utf8')
    old_pin="PIN='"+digest(old_raw)+"'"
    new_pin="PIN='"+digest(new_raw)+"'"
    mgr=files['manage.py'].decode('utf8')
    require(mgr.count(old_pin)==1,'unexpected manage.py pin')
    mgr=mgr.replace(old_pin,new_pin,1)
    compile(mgr,'manage.py','exec')
    files['manage.py']=mgr.encode('utf8')
    files['manifest.json']=new_raw
    require(len([k for k in files if k.startswith('payload/')])==32,'payload count')
    for name,row in new_meta['payload'].items():
        require(digest(files['payload/'+name])==row['sha'],'payload sha '+name)
    return files


def summarize_trials():
    def load_run(stage,tag):
        p=json_load(stage/tag/'pair.json')
        r=json_load(stage/tag/'result.json')
        return dict(
            tag=tag,
            cache=bool(p['cache']),
            pbr=round(p['pbr'],6),
            game_input=round(p['steps']['game_input'],6),
            before_listeners=round(p['steps']['before_listeners'],6),
            listeners=round(p['steps']['listeners'],6),
            ready=round(p['ready'],6),
            loaded=p['loaded'],
            events=p['events'],
            cache_start=p['cacheStart'],
            cache_end=p['cacheEnd'],
            metrics=p['metrics'],
            cpu=p['cpu'],
            kid_totals_sha256=r.get('kid_totals_sha256'),
        )

    pairs_runs=[load_run(PAIRS_STAGE,f'B{i}') for i in range(1,9)]
    pairs_map={x['tag']:x for x in pairs_runs}
    pair_defs=[('pair1','B1','B2'),('pair2','B4','B3'),('pair3','B6','B5'),('pair4','B7','B8')]
    pair_deltas=[]
    for name,off_t,on_t in pair_defs:
        off,on=pairs_map[off_t],pairs_map[on_t]
        require(not off['cache'] and on['cache'],'pair polarity')
        require(on['metrics']['hits']==on['metrics']['compile']+on['metrics']['compile2']>0,'reuse hits')
        require(on['metrics']['native']==0 and on['metrics']['written']==0 and on['metrics']['ioErrors']==0,'reuse clean')
        pair_deltas.append(dict(
            pair=name,off=off_t,on=on_t,
            pbr_saved=round(off['pbr']-on['pbr'],6),
            game_input_saved=round(off['game_input']-on['game_input'],6),
            ready_saved=round(off['ready']-on['ready'],6),
            g2d_cpu_diff=round(on['cpu']['game_to_data']['mean_busy']-off['cpu']['game_to_data']['mean_busy'],3),
        ))
    offs=[x for x in pairs_runs if not x['cache']]
    ons=[x for x in pairs_runs if x['cache']]
    def agg(key):
        a=[x[key] for x in offs]
        b=[x[key] for x in ons]
        return dict(
            off_mean=round(statistics.mean(a),6),
            on_mean=round(statistics.mean(b),6),
            mean_saved=round(statistics.mean(a)-statistics.mean(b),6),
            off_median=round(statistics.median(a),6),
            on_median=round(statistics.median(b),6),
            median_saved=round(statistics.median(a)-statistics.median(b),6),
        )
    commit_runs=[load_run(COMMIT_STAGE,'B1'),load_run(COMMIT_STAGE,'B2')]
    b1,b2=commit_runs
    require(not b1['cache_start'] and b1['cache_end']==b2['cache_start']==b2['cache_end'],'commit cache linkage')
    require(b1['metrics']['written']==84 and b1['metrics']['rejected']==0 and b1['metrics']['ioErrors']==0,'cold commit')
    require(b2['metrics']['hits']==118 and b2['metrics']['loaded']==84 and b2['metrics']['written']==0 and b2['metrics']['ioErrors']==0,'hot reuse')

    p_ver=json_load(PAIRS_STAGE/'verified.json')
    p_cnt=json_load(PAIRS_STAGE/'total-count.json')
    p_hlth=json_load(PAIRS_STAGE/'health-final.json')
    c_ver=json_load(COMMIT_STAGE/'verified.json')
    c_cnt=json_load(COMMIT_STAGE/'total-count.json')
    c_hlth=json_load(COMMIT_STAGE/'health-final.json')
    require(p_ver['lease_released'] and p_ver['rootbuilder'] and p_ver['running']==0 and not p_hlth['incidents'],'pairs restore')
    require(c_ver['lease_released'] and c_ver['rootbuilder'] and c_ver['running']==0 and not c_hlth['incidents'],'commit restore')
    return dict(
        dll_sha256=D3D_SHA,
        cache_sha256=b1['cache_end'],
        cache_bytes=b1['metrics']['diskBytes'],
        reuse_pairs=dict(
            order=['B1:off','B2:on','B3:on','B4:off','B5:on','B6:off','B7:off','B8:on'],
            runs=pairs_runs,
            pairs=pair_deltas,
            effects=dict(pbr=agg('pbr'),game_input=agg('game_input'),ready=agg('ready')),
            restoration=dict(controls_verified=p_ver['controls_verified'],test_files_absent=p_ver['test_files_absent'],
                             launch_delta=p_cnt['delta'],sessions=p_hlth['sessions'],processes=p_hlth['processes'],
                             incidents=len(p_hlth['incidents']),lease_released=p_ver['lease_released']),
        ),
        cold_commit_check=dict(
            runs=commit_runs,
            restoration=dict(controls_verified=c_ver['controls_verified'],test_files_absent=c_ver['test_files_absent'],
                             launch_delta=c_cnt['delta'],sessions=c_hlth['sessions'],processes=c_hlth['processes'],
                             incidents=len(c_hlth['incidents']),lease_released=c_ver['lease_released']),
        ),
    )


def guide(doc):
    eff=doc['reuse_pairs']['effects']
    c1,c2=doc['cold_commit_check']['runs']
    return f"""# Skyrim 모드팩 시작 시간 시험판 (공통 24 + 3프레임워크 8 = 32파일)

**로컬 연구 패키지**이며 공개 배포 전 버전이다. 145차 구성(공통 23 + KID·OAR·SkyPatcher 8)의 공통 계층에 `StartupD3DCache.dll` 1개를 추가했다. 파일 적용은 선택한 MO2 설치 폴더 전체에 영향을 준다. 다른 프로필로 전환하기 전에 반드시 복원한다.

- Windows x64, Steam Skyrim SE 1.6.1170, SKSE 2.2.8, Address Library, MO2 2.5.2, 독립된 Stock Game, 검증된 Faster USVFS 구성을 전제로 한다. 정확한 바이너리와 설치 구조는 `검사.cmd`가 확인한다.
- **공통 계층(core, 24파일)**: VFS 4개 + 공용 SKSE/설정 19개 + `StartupD3DCache.dll`. 특정 모드 이름이나 DLL 버전에 의존하지 않으며, 시작 중 `d3dcompiler*.dll`의 `D3DCompile`/`D3DCompile2` 결과를 `%LOCALAPPDATA%\\SkyrimStartup\\D3DCache\\startup-v1.bin`(상한 32MiB·1,024건)에 캐시한다.
- **3프레임워크 계층(clients, +8파일 = 32파일)**: KID·OAR 시험 DLL 우선 적용 + SkyPatcher 원본 유지 폼 조회 가속. 세 원본 중 하나라도 누락·버전 불일치하면 `clients` 검사를 거부한다. 공통 24파일만 적용하려면 아래의 `--mode core` 명령을 먼저 사용한다.
- **실측 요약** (145차 31파일 위 교대 4쌍, 웜 OS 파일 캐시): `PBR→Init3D` 평균 {eff['pbr']['off_mean']:.3f}초 → {eff['pbr']['on_mean']:.3f}초({eff['pbr']['mean_saved']:+.3f}초 단축, 4/4), `게임→입력` 평균 {eff['game_input']['off_mean']:.3f}초 → {eff['game_input']['on_mean']:.3f}초({eff['game_input']['mean_saved']:+.3f}초 단축, 4/4), 전체 평균 {eff['ready']['off_mean']:.3f}초 → {eff['ready']['on_mean']:.3f}초({eff['ready']['mean_saved']:+.3f}초, 중앙값 {eff['ready']['median_saved']:+.3f}초, 3/4 단축). 별도 빈 캐시 최초 생성({c1['ready']:.3f}초, 84건 저장·불일치 0) 및 2회차 재사용({c2['ready']:.3f}초, 118/118 적중)을 확인했다.
- 복원 시 설치된 DLL·설정은 원상복구되지만 `%LOCALAPPDATA%\\SkyrimStartup\\D3DCache\\startup-v1.bin` 사용자 캐시 파일은 유지된다. 실물 키보드, 콜드 OS 캐시, 장시간 플레이, 다른 PC·모드팩은 미검증이다.

## 실행 및 복원

1. 기존 시험판이 있으면 먼저 원래 방법으로 복원한다. MO2, 게임과 도구를 종료하고 중요한 설정·세이브를 백업한다. 압축은 MO2 폴더 밖에 푼다.
2. 적용할 모드를 먼저 고른다.
   - **32파일 전체(`clients`, 기본)**: `검사.cmd`로 `ModOrganizer.exe`가 있는 폴더를 선택한다. 검사에 실패하면 중단하고, 통과하면 `적용.cmd`와 `확인.cmd`를 실행한다.
   - **공통 24파일만(`core`, KID·OAR·SkyPatcher 조건 미충족 포함)**: `검사.cmd` 대신 아래 명령으로 먼저 검사한 뒤 적용한다.

```
py -3 -I -B -X utf8 manage.py check --mode core
py -3 -I -B -X utf8 manage.py enable --mode core
py -3 -I -B -X utf8 manage.py verify
```

3. 평소 MO2의 SKSE 바로가기로 실행해 확인한다. 프로필 전환·모드 업데이트·시험 종료 전에 MO2와 게임을 종료하고 `복원.cmd`를 실행한다.
"""


def drill(base,proof):
    src=rooted(base)
    profile,initial=settings(src)
    spec=json_load(proof)
    require(simple(spec['archive']),'archive name')
    zpath=DIST/spec['archive']
    require(sha(zpath)==spec['sha256'],'archive changed')
    with TemporaryDirectory(prefix='ss-d3d-') as tmp,ZipFile(zpath) as z:
        folder=Path(tmp).resolve()
        require(not folder.is_relative_to(src),'temporary folder')
        kit=folder/'kit'
        unpack(z,kit)
        require(sha(kit/'manifest.json')==spec['manifest'],'manifest')
        m=json_load(kit/'manifest.json')
        require(set(m['dependencies'])==set(ORIGINALS.values()) and len(m['payload'])==32,'manifest shape')
        require(m['payload'][D3D_NAME]['layer']=='core' and m['payload'][D3D_NAME]['sha']==D3D_SHA,'d3d entry')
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
        # Conflict checks: both ActiveStartup.dll and StartupD3DCache.dll must be rejected.
        for cname in ('ActiveStartup.dll',D3D_NAME):
            test=mod/'SKSE/Plugins'/cname
            write_once(test,b'test conflict only')
            before=snapshot(r)
            why=invoke(script,r,'check',expected=2)
            require(cname in why and before==snapshot(r),'conflict detection '+cname)
            test.rename(folder/('conflict-'+cname))
        switch=mod/'SKSE/Plugins'/'OARStartup.fastSort'
        write_once(switch,b'preexisting switch')
        before=snapshot(r)
        why=invoke(script,r,'check',('--mode','core'),expected=2)
        require(switch.name in why and before==snapshot(r),'inactive client switch accepted')
        switch.rename(folder/'simulated-marker')
        missing=[]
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
        for mode,n in (('clients',32),('core',24),('vfs',4)):
            flags=('--mode',mode) if mode!='clients' else ()
            invoke(script,r,'check',flags)
            require(snapshot(r,(VAULT,))==before,'check wrote a file')
            invoke(script,r,'enable',flags)
            invoke(script,r,'verify')
            count=0
            for f,record in m['payload'].items():
                target=r/f if f in VFS else path/f
                use=mode=='clients' or record['layer'] in ('vfs',mode)
                if use:
                    require(sha(target)==record['sha'],'payload mismatch '+f)
                    count+=1
                else:require(not target.exists(),'unselected module '+f)
            require(count==n and (r/'ModOrganizer.ini').read_bytes()==text.encode(),'wrong selection or INI')
            invoke(script,r,'restore')
            require(before==snapshot(r,(VAULT,)),'restoration')
            runs.append(dict(mode=mode,count=count,verified=True,restored=True))
    require(not folder.exists(),'private fixture remains')
    return dict(archive=spec['archive'],sha256=spec['sha256'],runs=runs,
                prerequisites=6+len(m['required'])+len(m['loader'])+len(m['dependencies']),
                original_files=len(before),conflict_rejected=['ActiveStartup.dll',D3D_NAME],
                missing_and_mismatch_rejected=missing,orphan_switch_rejected=True,
                ini_unchanged=True,live_install=False,launched_game=False)


def check_live(base,proof):
    src=rooted(base)
    spec=json_load(proof)
    zpath=DIST/spec['archive']
    require(sha(zpath)==spec['sha256'],'archive changed')
    out=[]
    with TemporaryDirectory(prefix='ss-check-') as tmp,ZipFile(zpath) as z:
        kit=Path(tmp)/'kit'
        unpack(z,kit)
        script=kit/'manage.py'
        for mode in ('clients','core','vfs'):
            flags=('--mode',mode) if mode!='clients' else ()
            msg=invoke(script,src,'check',flags)
            out.append(dict(mode=mode,passed=True,summary=msg.strip().splitlines()[-1] if msg.strip() else ''))
    return dict(archive=spec['archive'],sha256=spec['sha256'],live_readonly=True,modes=out)


def pack():
    DIRECT.mkdir(parents=True,exist_ok=True)
    doc=summarize_trials()
    comp_path=DIRECT/'comparison.json'
    comp_raw=(json.dumps(doc,indent=2,ensure_ascii=False)+'\n').encode('utf8')
    if not comp_path.exists():write_once(comp_path,comp_raw)
    require(json_load(comp_path)==json.loads(comp_raw),'comparison mismatch')
    files=contents()
    files['README.md']=guide(doc).encode('utf8')
    body=archive(files)
    with ZipFile(BytesIO(body)) as z:
        got={n:z.read(n) for n in z.namelist()}
        require(got==files,'archive verify')
    h=digest(body)
    name='SkyrimStartup-AE1170-Clients-D3D-'+h[:10]+'.zip'
    dest=DIST/name
    if not dest.exists():write_once(dest,body)
    require(sha(dest)==h,'archive already exists with another hash')
    rec=dict(archive=name,size=len(body),sha256=h,manifest=digest(files['manifest.json']),
             d3d_sha256=D3D_SHA,payload_counts=dict(clients=32,core=24,vfs=4))
    proof=DIRECT/'package.json'
    if not proof.exists():write_once(proof,(json.dumps(rec,indent=2)+'\n').encode('utf8'))
    require(json_load(proof)==rec,'existing proof differs')
    print(json.dumps(rec,indent=2))
    return rec


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',nargs='?',default='pack',choices=('pack','rehearse','check'))
    cli.add_argument('--source',type=Path)
    cli.add_argument('--out',type=Path)
    args=cli.parse_args()
    if args.action=='pack':
        pack()
    elif args.action=='rehearse':
        res=drill(args.source,DIRECT/'package.json')
        if args.out:write_once(args.out,(json.dumps(res,indent=2,ensure_ascii=False)+'\n').encode('utf8'))
        print(json.dumps(res,indent=2,ensure_ascii=False))
    elif args.action=='check':
        res=check_live(args.source,DIRECT/'package.json')
        if args.out:write_once(args.out,(json.dumps(res,indent=2,ensure_ascii=False)+'\n').encode('utf8'))
        print(json.dumps(res,indent=2,ensure_ascii=False))
