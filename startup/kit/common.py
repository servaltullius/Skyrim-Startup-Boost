"""Package exactly the measured common files. No mod client replacements."""
from pathlib import Path
from zipfile import ZipFile
from io import BytesIO
import json,sys
ROOT=Path(__file__).resolve().parents[2]
if not __package__ and sys.path and Path(sys.path[0]).resolve()==Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0,str(ROOT))
from startup.commonpack.prepare import BASE,MORE,STEPS,VFS,reference,replace,members,DIST
from startup.commonpack.verify import TAGS,CORE,EXT,deltas,selected,validate_times,segment
from startup.kit.manage import digest,sha,json_load,write_once,require
from startup.walkcache.build_addon import archive

DIRECT=ROOT/'verification/commonLayer'
STAGE=ROOT/'.local/commonLayerTrial'


def tested():
    doc=json_load(DIRECT/'comparison.json')
    plan,_=reference()
    rows=doc['runs']
    validate_times(rows)
    require(doc['plan']==plan and [r['label']for r in rows]==TAGS and doc['effects']==deltas(rows),
            'uncorroborated comparison')
    require(doc['core']==CORE and doc['extended']==EXT and len(rows)==9,'pairing')
    restored=doc['restoration']['restored']
    require(restored['lease_released'] and restored['rootbuilder'] and not restored['running'] and
            restored['controls_verified']==28 and doc['restoration']['total_launches']==9,'incomplete restore')
    events=json_load(DIRECT/'dispatch.json')
    for r,event in zip(rows,events,strict=True):
        require(r['timeline']==segment(r,event) and r['matches'] and r['copy']==rows[0]['copy'] and
                r['copy']['screenshots']==doc['restoration']['images'],'run evidence')
        k=r['label']
        if k.startswith('A'):continue
        opt=selected(plan,k,json_load(STAGE/f'layer-{k}.json'))
        require(not r['order']['changed_version_labels'] and r['order']['existing']==rows[0]['loaded']
                and r['ini']['fast']==r['strings']['fast']==int(opt)
                and not r['window']['fast'] and r['branches']['fast']==r['storage']['fast']==1,
                'effective modes')
        if opt:
            require(r['early']['fast']==r['wait']['fast']==r['placement']['fast']==1,'scheduling')
    require(rows[-2]['save']['indices']==[0,1,0] and rows[-2]['save']['frames']>200,'save')
    effect=doc['effects']['ready']
    require(min(effect['core_minus_extended'])>0 and effect['stock_minus_core']>0 and
            effect['extended_median']<effect['core_median'],'inconsistent speedup')
    return doc


def standalone(data,original,manifest):
    # Keep installation, integrity checks, backup and restoration byte-identical.
    # Both optional switches of the previous CLI are deliberately unavailable.
    src=data.decode('utf8')
    src=replace(src,"PIN='"+original+"'","PIN='"+manifest+"'")
    require(src.count("'tested'")==5,'manager interface drift')
    src=src.replace("'tested'","'shared'")
    options=[s for s in src.splitlines() if any("p.add_argument('--"+k+"'" in s for k in ('wait','photos'))]
    require(len(options)==2,'unrecognized CLI')
    src=replace(src,'\n'.join(options),'    p.set_defaults(wait=False,photos=False)')
    src=replace(src,"type(wait) is bool and (not wait or mode!='vfs')","wait is False")
    src=replace(src,"require(not photos or mode!='vfs',","require(photos is False,")
    compile(src,'manage.py','exec')
    return src.encode()


def contents(plan,z):
    origin=z['manifest.json']
    meta=json.loads(origin)
    all_files={**plan['vfs'],**plan['core'],**plan['extra']}
    require(set(all_files)==set(VFS)|BASE|MORE and len(all_files)==23,'file list')
    ref=meta['payload']
    require(all(ref[k]['sha']==digest(z['payload/'+k])==v for k,v in all_files.items()),'file integrity')
    files={k:v for k,v in z.items() if k.startswith(('licenses/','source/shareddirs/','source/sharedstrings/'))}
    for k in all_files:files['payload/'+k]=z['payload/'+k]
    for k in ('검사','적용','확인','복원'):
        name=k+'.cmd'
        item=z[name].decode('utf8')
        if k in ('검사','적용'):
            require(item.count('--photos --wait')==2,'launcher')
            item=item.replace('--photos --wait','--mode shared')
        require('--wait' not in item and '--photos' not in item and '--mode tested' not in item,'unexpected switch')
        files[name]=item.replace('\r','').replace('\n','\r\n').encode('utf8')
    meta['payload']={k:dict(layer='shared' if k in MORE else v['layer'],sha=v['sha'])
                     for k,v in ref.items() if k in all_files}
    meta['dependencies']={}
    extra={k for k in ref if k not in all_files and (k.startswith(('SkyrimStartup','KID-Startup','OARStartup'))
             or k=='ModexRecords.fast')}
    meta['blocked']=sorted(set(meta['blocked'])|extra)
    require(not set(meta['blocked']).intersection(all_files),'exclusions')
    raw=(json.dumps(meta,sort_keys=True,indent=2)+'\n').encode()
    files['manifest.json']=raw
    files['manage.py']=standalone(z['manage.py'],digest(origin),digest(raw))
    return files

def guide(doc):
    v=doc['effects']['ready']
    save=doc['runs'][-2]
    return f"""# Skyrim 공통 시작 가속 시험판 122

**이 PC에서 원래 구성 평균 {v['stock']:.2f}초, 기본 {v['core']:.2f}초, 확장 {v['extended']:.2f}초를 기록했다.** 매번 게임과 MO2를 모두 종료한 뒤 시작했다. 활성 모드 4,404개와 데이터 플러그인 4,262개를 켠 같은 프로필 하나의 결과다. 파일 캐시는 유지했다. 121차의 개별 모드 교체본과 함께 설치하지 않는다.

## 범위

- 공유 파일을 쓰므로 모든 프로필에 영향을 줄 수 있다. 현재는 지원 조건이 같은 개인용 실험 환경에서만 사용한다. 장기간 플레이, 실물 키보드, 다른 팩과 PC는 미검증이다. 이전 통합판을 연구하던 중 별도 구성에서 정체가 두 차례 있었다. 원인은 미확정이다.
- Steam Skyrim SE 1.6.1170, SKSE 2.2.8, Address Library, MO2 2.5.2와 기존 Faster USVFS의 확인된 파일 조합만 허용한다. MO2 아래의 Stock Game, mods, profiles, overwrite/SKSE/Plugins 구조가 필요하다. Python 3.11 이상과 Windows의 py 명령을 사용한다.
- 확장형(shared)에는 가상 파일 시스템 4개 파일과 SKSE 플러그인 및 설정 19개가 있다. 기본형(core)은 총 15개다. 확장형은 시작 시 CPU 코어 배정, 대기, 문자열 및 INI 처리도 조정한다. VFS만 따로 검사할 수 있다.
- KID, OAR, Wheeler, Modex, PGLite, Compass, LoadAccel, Engine Fixes 등 개별 모드 파일을 이 패키지로 교체하지 않는다. 원래 사진 동기화와 Faster Cell Lookup 설정을 유지한다. 다른 가속 모드와의 모든 충돌을 자동으로 검출할 수는 없다.

## 설치와 복원

1. MO2와 게임을 종료한다. 이전 시험판이 있으면 해당 버전의 추가 기능과 본체를 먼저 복원한다. 원래 프로필과 게임을 백업하고 별도 폴더에 이 압축을 푼다.
2. 검사.cmd에서 ModOrganizer.exe가 있는 폴더를 선택한다. 중복 파일이나 버전 문제로 검사가 중단되면 설치하지 않는다. 버전이나 해시 조건을 임의로 변경하지 않는다.
3. 적용.cmd로 해당 폴더를 선택해 확장형 23개 파일을 적용한다. 확인.cmd로 파일을 확인한다. 기본형 15개만 적용하려면 압축을 푼 위치에서 아래 명령을 사용한다. 폴더 선택 창이 열린다.

```
py -3 -I -B -X utf8 manage.py check --mode core
py -3 -I -B -X utf8 manage.py enable --mode core
```

4. 원래 SKSE 바로가기로 실행한다. 시험 세이브로 확인하고 문제가 있으면 종료한 뒤 복원한다. 프로필을 바꾸기 전이나 시험을 마친 뒤에도 MO2 및 게임을 종료하고 복원.cmd를 실행한다. 백업은 StartupKit-Backups에 보관한다.
5. 원본과 일치하지 않거나 파일이 바뀌면 복원을 중단할 수 있다. 이 경우 백업, 생성된 파일과 현재 파일을 그대로 보존한다. 확인 없이 덮어쓰지 않는다.

이 시험에서 자동 입력으로 메뉴 이동과 세이브 로딩 후 플레이어 및 HUD 상태를 {save['save']['frames']}프레임 간격으로 확인했다. 실물 입력 확인은 별도다. 이 파일은 로컬 연구용이며 공개 배포를 준비한 패키지에 해당하지 않는다.
"""


def pack():
    doc=tested()
    plan,source=reference()
    files=contents(plan,source)
    files['README.md']=guide(doc).encode('utf8')
    body=archive(files)
    with ZipFile(BytesIO(body)) as z:require(members(z)==files,'archive')
    h=digest(body)
    name='SkyrimStartup-AE1170-Common-122-'+h[:10]+'.zip'
    dest=DIST/name
    if not dest.exists():write_once(dest,body)
    require(sha(dest)==h,'output collision')
    rec=dict(archive=name,size=len(body),sha256=h,manifest=digest(files['manifest.json']))
    f=DIRECT/'package.json'
    if not f.exists():write_once(f,(json.dumps(rec,indent=2)+'\n').encode())
    require(json_load(f)==rec,'existing package differs')
    print(rec)


if __name__=='__main__':pack()
