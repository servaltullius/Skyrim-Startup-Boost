"""Local kit matching only the measured common setup and its three consumers."""
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import json
from startup.commonpack.clients import GROUPS,ORIGINALS,selection
from startup.commonpack.prepare import ROOT,DIST,VFS,reference,replace,members
from startup.commonpack.verify import TAGS,comparison
from startup.kit.common import contents as common_contents
from startup.kit.manage import digest,sha,json_load,write_once,require
from startup.kit.portability import package,rules
from startup.walkcache.build_addon import archive

DIRECT=ROOT/'verification/portableClients'
STAGE=ROOT/'.local/portableClientsTrial'


def manifest(base,full,plan):
    extra=plan['extra']
    names={name for files in GROUPS.values() for name in files}
    require(len(names)==8 and set(extra)==names and set(ORIGINALS)==set(GROUPS),'client selection')
    common=plan['core']|plan['vfs']
    require(set(plan['vfs'])==set(VFS) and len(common)==23 and names.isdisjoint(common),'base selection')
    require(not base['dependencies'] and {k:v['sha'] for k,v in base['payload'].items()}==common,
            'unexpected base configuration')
    require(all(full[k]==base[k] for k in ('mo2','runtime','required','prior','loader','schema')),
            'incompatible prerequisites')
    require(all(full['payload'][k]['sha']==v for k,v in extra.items()),'unknown client checksum')
    data=dict(base)
    data['blocked']=sorted((set(base['blocked'])|set(full['blocked']))-names)
    data['dependencies']={k:full['dependencies'][k] for k in sorted(ORIGINALS.values())}
    data['payload']={k:dict(layer=('vfs' if k in VFS else 'core' if k in common else 'clients'),sha=v)
                     for k,v in (common|extra).items()}
    deps,blocked=rules(data)
    require(set(deps)==set(ORIGINALS.values())|set(base['required']) and len(data['dependencies'])==3
            and set(data['blocked']).isdisjoint(data['payload']) and names-set(deps)<=blocked,
            'unexpected compatibility rules')
    return data


def manager(source,old,new,forbidden):
    code=source.decode('utf8')
    code=replace(code,"PIN='"+old+"'","PIN='"+new+"'")
    require(code.count("'shared'")==5,'unsupported common kit')
    code=code.replace("'shared'","'clients'")
    # Core-only mode must still reject a previously installed standalone client switch.
    line="            provided=providers(self.root,profile,blocked|deps.keys())"
    code=replace(code,line,"            if mode=='core':blocked.update("+repr(sorted(forbidden))+")\n"+line)
    compile(code,'manage.py','exec')
    return code.encode('utf8')


def contents():
    plan,source=selection()
    files=common_contents(*reference())
    before=files['manifest.json']
    ref=json.loads(before)
    require(ref==package('commonLayer'),'common kit drift')
    data=manifest(ref,package('earlyViews'),plan)
    for k,h in plan['extra'].items():
        key='payload/'+k
        require(digest(source[key])==h and key not in files,'unexpected file')
        files[key]=source[key]
    for name in ('검사.cmd','적용.cmd'):
        script=files[name].decode('utf8')
        require(script.count('--mode shared')==2,'unexpected launcher')
        files[name]=script.replace('--mode shared','--mode clients').encode('utf8')
    raw=(json.dumps(data,sort_keys=True,indent=2)+'\n').encode()
    files['manage.py']=manager(files['manage.py'],digest(before),digest(raw),
                               set(plan['extra'])-set(data['dependencies']))
    files['manifest.json']=raw
    for group in ('ordered','ahead','kid','resolve'):
        for p in sorted((ROOT/'startup'/group).iterdir()):
            if p.is_file() and p.suffix in ('.h','.hpp','.cpp','.patch'):
                files['source/'+group+'/'+p.name]=p.read_bytes()
    require({'licenses/kid/LICENSE','licenses/oar/COPYING','licenses/oar/EXCEPTIONS'}<=files.keys(),'licenses')
    require({k[8:]:digest(v) for k,v in files.items() if k.startswith('payload/')}==
            plan['core']|plan['extra']|plan['vfs'],'payload mismatch')
    return files


def tested():
    doc,events=comparison(STAGE,clients=True)
    require(json.loads(json.dumps(doc))==json_load(DIRECT/'comparison.json') and
            json.loads(json.dumps(events))==json_load(DIRECT/'dispatch.json'),'comparison differs from log files')
    for tag in TAGS:
        health=json_load(STAGE/('health-'+tag+'.json'))
        require(health['sessions']==1 and health['processes']==2 and not health['incidents'],'session incidents')
    state=doc['restoration']['restored']
    require(state['lease_released'] and state['rootbuilder'] and not state['running']
            and state['controls_verified']>=28 and doc['restoration']['total_launches']==len(TAGS),'restoration')
    effect=doc['effects']['ready']
    require(min(effect['core_minus_extended'])>0 and effect['stock_minus_core']>0 and
            effect['extended_median']<effect['core_median'],'inconsistent speedup')
    return doc


def guide(doc):
    val=doc['effects']['ready']
    save=doc['runs'][-2]['save']
    return f"""# Skyrim 모드팩 시작 시간 시험판 145

**개인용 연구 패키지**이며 공개 배포 전 버전이다. 파일 적용은 선택한 MO2 설치 폴더 전체에 영향을 준다. 다른 프로필로 전환하기 전에 반드시 복원한다.

- Windows x64, Steam Skyrim SE 1.6.1170, SKSE 2.2.8, Address Library, MO2 2.5.2, 독립된 Stock Game, 시험한 Faster USVFS 구성을 전제로 한다. 정확한 바이너리와 설치 구조는 검사.cmd가 확인한다.
- 122차 확장 구성 23개 파일에 8개를 더한다. KID와 OAR은 원본을 유지하고 overwrite에 놓인 두 시험 DLL에 우선순위를 준다. SkyPatcher 원본은 그대로 쓰고 별도의 폼 조회 DLL을 더한다. 버전이 다른 세 모드, 기존 시험 파일, 충돌 파일이 있으면 중단한다. PGLite, Wheeler, LoadAccel과 Community Shaders의 특정 빌드는 요구하지 않는다.
- 이 PC의 한 프로필에서 MO2와 게임을 매번 닫고 원래 실행 경로로 시작했다. 메뉴 입력 준비까지 원본 두 번 평균 {val['stock']:.3f}초, 공통판 세 번 {val['core']:.3f}초, 세 모드 추가 세 번 {val['extended']:.3f}초였다. 공통판 첫 실행 {doc['runs'][1]['timeline']['ready']:.3f}초는 별도로 측정했다. Windows 파일 캐시가 유지됐고 매번 PC를 재시동하지 않았다. 다른 팩에서 같은 효과나 호환성을 보장하지 않는다.
- 마지막 회차에서 메뉴 선택 0 → 1 → 0과 시험 세이브 전환을 확인했다. 로드 후 {save['frames']}프레임 간격으로 HUD·플레이어·입력 상태를 확인했다. 실물 키보드, 장시간 플레이와 모든 퀘스트는 확인하지 않았다.

## 실행 및 복원

1. 먼저 기존 시험판을 원래 방법으로 복원한다. 중요한 설정과 세이브를 백업하고 게임, MO2와 관련 도구를 종료한다. 압축은 게임과 MO2 폴더 외부에 푼다. Windows용 Python 3과 py 실행기가 필요하다.
2. 검사.cmd를 실행해 ModOrganizer.exe가 있는 폴더를 선택한다. 검사가 실패하면 적용하지 않는다. 해시나 버전 조건을 임의로 바꾸지 않는다.
3. 적용.cmd와 확인.cmd로 같은 설치 폴더를 선택한다. 세 모드 추가 구성을 원하지 않으면 적용 전에 다음 두 명령으로 공통판만 검사하고 적용할 수 있다.

```
py -3 -I -B -X utf8 manage.py check --mode core
py -3 -I -B -X utf8 manage.py enable --mode core
```

4. 평소 쓰던 MO2의 SKSE 바로가기로 실행하고 시험용 세이브를 사용한다. 사진과 Root Builder 설정은 유지된다.
5. 시험 종료, 프로필 변경이나 모드 업데이트 전에 MO2와 게임을 종료한 다음 복원.cmd를 실행한다. StartupKit-Backups에 원본이 보관된다. 복원이 중단되면 백업과 현재 파일을 보존하고 변경된 파일부터 확인한다.
"""


def pack():
    doc=tested()
    files=contents()
    files['README.md']=guide(doc).encode('utf8')
    body=archive(files)
    with ZipFile(BytesIO(body)) as z:require(members(z)==files,'archive')
    h=digest(body)
    name='SkyrimStartup-AE1170-Clients-145-'+h[:10]+'.zip'
    dest=DIST/name
    if not dest.exists():write_once(dest,body)
    require(sha(dest)==h,'archive already exists with another hash')
    rec=dict(archive=name,size=len(body),sha256=h,manifest=digest(files['manifest.json']))
    proof=DIRECT/'package.json'
    if not proof.exists():write_once(proof,(json.dumps(rec,indent=2)+'\n').encode())
    require(json_load(proof)==rec,'existing proof differs')
    print(rec)


if __name__=='__main__':pack()
