"""Rebuild the personal 128 bundle using only the artifacts from measured launches."""
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
if not __package__ and sys.path and Path(sys.path[0]).resolve()==Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0,str(ROOT))
from startup.kit.resources import (DIST, VFS, DIRECT, require, archive, members, require_matching_vfs,
                                   digest, sha, json_load, write_once)
from startup.earlyviews.render import script, PIN
from startup.earlyviews.verify import verify, FLAGS
from startup.shareddirs.key_parts import script as previous
from startup.walkcache.addon import canonical, TEMPLATE, HELPER
from startup.walkcache.build_addon import script_settings

OUT=ROOT/'verification/earlyViews'
TRIAL=ROOT/'.local/earlyArmedTrial'
BINARY=ROOT/'.local/earlyViews128b/lib'/VFS
BASE='46BB45E0A7F3AE9D9A0979AE26FD26C7D0D2B945141B575ED55F32DCC8E9224B'


def replace_once(src,old,new):
    require(src.count(old)==1 and old!=new,'unexpected or redundant replacement')
    return src.replace(old,new)


def repin(files,code,manifest,value):
    raw=files[manifest]
    files[code]=replace_once(files[code],digest(raw).encode('ascii'),digest(value).encode('ascii'))
    files[manifest]=value
    compile(files[code],code,'exec')


def catalog(raw,source,binary):
    with ZipFile(BytesIO(raw)) as z:
        files=members(z)
    cfg=json.loads(files['catalog.json'])
    require(set(cfg['files'])=={TEMPLATE,HELPER} and
            all(digest(files[k])==v for k,v in cfg['files'].items()) and
            files[TEMPLATE]==previous(None),'unrecognized catalog')
    old=cfg['tested'][VFS]
    require(old==digest(source) and old.lower().encode() in files[TEMPLATE],'original VFS binding')
    pin=digest(binary)
    require(pin==PIN.upper(),'different VFS binary')
    opts=script_settings((TRIAL/'held/StartupCatalog.py').read_bytes())
    template=replace_once(files[TEMPLATE],old.lower().encode(),pin.lower().encode())
    require(template==script(None) and
            template.replace(b'SETTINGS = None',b'SETTINGS = '+ascii(opts).encode('ascii'))==
            script(opts)==(TRIAL/'held/StartupCatalog.py').read_bytes(),'VFS template not from measured run')
    files[TEMPLATE]=template
    cfg['files'][TEMPLATE]=digest(template)
    cfg['tested'][VFS]=pin
    repin(files,'catalog.py','catalog.json',canonical(cfg))
    note=files['README.md'].decode('utf8').replace('Catalog 126','Catalog 128').replace('126차','128차')
    require('Catalog 128' in note and '128차' in note and '126차' not in note,'add-on instructions')
    files['README.md']=note.encode('utf8')
    require_matching_vfs(binary,files)
    return archive(files)


def payload_hashes(trial):
    held=trial/'held'
    before=json_load(trial/'before.json')
    entries={key:v['sha'] for key,v in before['B'].items()}
    def add(name,pin):
        require(name not in entries,'duplicate '+name)
        entries[name]=pin
    for name,pin in before['plugins'].items():add(name,pin)
    for path in held.iterdir():
        if path.name.startswith(('B9-','exit-')):
            add(path.name.split('-',1)[1],sha(path))
    add('SkyrimStartupPixels.fast',sha(held/'mode-9-fast'))
    add('FasterCellLookup.ini',sha(held/'restore-FasterCellLookup.ini'))
    return entries


def upgrade(meta,observed):
    audit,fast=FLAGS
    v=meta['payload']
    require(audit not in meta['blocked'] and not {audit,fast}.intersection(v) and
            fast not in meta['blocked'] and v[VFS]['layer']=='vfs','unexpected previous layout')
    require(v[VFS]['sha']!=PIN.upper() and observed[VFS]==PIN.upper(),'unmeasured replacement')
    require(observed[fast]==v['SkyrimStartupBulk.fast']['sha'],'marker content changed')
    target={k:x['sha'] for k,x in v.items()}
    target.update({VFS:PIN.upper(),fast:observed[fast]})
    require(target==observed,'measured payload differs')
    v[VFS]['sha']=PIN.upper()
    v[fast]=dict(sha=observed[fast],layer='tested')
    meta['blocked']=sorted(meta['blocked']+[audit])


def instructions(old,summary):
    text=old.decode('utf8')
    title,first,rest=text.split('\n\n',2)
    require(first.startswith('**126차') and '45.866' in first,'missing base measurements')
    timing=summary['effect']['ready']
    require(len(timing['paired_delta'])==3 and max(timing['paired_delta'])<0,'unconfirmed benefit')
    intro=('**128차 개인용 시험판**은 Steam 1.6.1170, MO2 2.5.2에서 확인했다. 활성 모드 4,404개와 데이터 플러그인 4,262개를 사용했다. '
           '매회 MO2와 게임이 모두 종료된 상태에서 같은 바로가기를 사용했다. MO2 생성부터 로딩 화면이 닫히고 SPS 입력 폴링이 확인될 때까지 측정했다. Windows 파일 캐시는 유지했다. '
           f"같은 빌드에서 초기 목록을 끄면 3회 평균 {timing['control_mean']:.3f}초, 켜면 {timing['early_mean']:.3f}초, 최단 {min(timing['early']):.3f}초였다. "
           '이전 126차에서 원래 팩 평균 145.600초와 그 시험판 평균 45.866초를 비교했다. 이번에는 원래 팩과 직접 재비교하지 않았다. '
           '목록 생성과 초기 대조는 일반 평균에서 제외했다. 재부팅 직후, 다른 팩과 장시간 플레이는 미검증이다.\n\n'
           '**초기 목록**은 tested에서만 켜진다. SkyrimStartupEarly.fast가 있고 게임과 관련 모듈 조건을 만족하면 게임 프로세스 안에서 SKSE 폴더 등의 목록을 미리 읽는다. '
           '게임을 미리 실행해 두지 않는다. 준비 전, 변경 알림, 시간 초과 또는 확인 실패 시 기존 조회로 돌아간다. 변경 감시가 원자적인 스냅샷을 보장하지는 않는다. '
           'MO2와 게임을 모두 닫은 상태에서만 모드 파일을 편집한다. 126차용 StartupCatalog와 섞지 않는다.')
    rest=replace_once(rest,'이번 9회에서는','126차 9회에서는')
    rest=replace_once(rest,'126차 본체의 49개','128차 본체의 50개')
    rest=replace_once(rest,'SKSE 파일 45개','SKSE 파일 46개')
    return (title+'\n\n'+intro+'\n\n'+rest).encode('utf8')


def kit():
    with TemporaryDirectory() as tmp:
        verify(TRIAL,Path(tmp))
        proof=json_load(Path(tmp)/'comparison.json')
    require(proof==json_load(OUT/'comparison.json'),'changed run data')
    spec=json_load(DIRECT/'package.json')
    prior=DIST/spec['archive']
    require(sha(prior)==spec['sha256']==BASE,'wrong base')
    with ZipFile(prior) as z:files=members(z)
    meta=json.loads(files['manifest.json'])
    require(digest(files['manifest.json'])==spec['manifest'] and
            {k:v['sha'] for k,v in meta['payload'].items()}==json_load(DIRECT/'comparison.json')['package']['files'],
            'base package manifest')
    tested=payload_hashes(TRIAL)
    upgrade(meta,tested)
    binary=BINARY.read_bytes()
    files['StartupCatalog.zip']=catalog(files['StartupCatalog.zip'],files['payload/'+VFS],binary)
    files['payload/'+VFS]=binary
    files['payload/'+FLAGS[1]]=(TRIAL/'held'/('B9-'+FLAGS[1])).read_bytes()
    require({n[8:]:digest(b) for n,b in files.items() if n.startswith('payload/')}==tested and
            len(tested)==50,'roundtrip payload')
    repin(files,'manage.py','manifest.json',(json.dumps(meta,sort_keys=True,indent=2)+'\n').encode())
    for name in ('Early.inl','prepare.py','keeparmed.py','render.py'):
        files['source/earlyviews/'+name]=(ROOT/'startup/earlyviews'/name).read_bytes()
    files['source/shareddirs/key_parts.py']=(ROOT/'startup/shareddirs/key_parts.py').read_bytes()
    files['README.md']=instructions(files['README.md'],proof)
    return files


def pack():
    files=kit()
    raw=archive(files)
    with ZipFile(BytesIO(raw)) as z:
        require(members(z)==files,'archive roundtrip')
        with ZipFile(BytesIO(z.read('StartupCatalog.zip'))) as dual:
            require_matching_vfs(z.read('payload/'+VFS),members(dual))
    pin=digest(raw)
    path=DIST/('SkyrimStartup-AE1170-Personal-128-'+pin[:10]+'.zip')
    if not path.exists():write_once(path,raw)
    require(sha(path)==pin,'archive collision')
    spec=dict(archive=path.name,size=len(raw),sha256=pin,manifest=digest(files['manifest.json']))
    receipt=OUT/'package.json'
    if not receipt.exists():write_once(receipt,(json.dumps(spec,indent=2)+'\n').encode())
    require(json_load(receipt)==spec,'existing receipt differs')
    print(spec)


if __name__=='__main__':pack()
