"""Build a local launch bundle from a verified archive and measured resource workers."""
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
if not __package__ and sys.path and Path(sys.path[0]).resolve()==Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0,str(ROOT))
from startup.kit.progress import (members, archive, require, sha, digest, json_load, write_once,
                                  DIST, VFS, require_matching_vfs, identities, segment)
from startup.resourcework.direct import (PREV, OUT, CLIENTS, FAST, REVIEW,
                                         TRIAL, clients, tested as measured_files)
from startup.resourcework.guarded import payload, healthy
from startup.resourcework.transform import PROJECTS, BASE
from startup.resourcework.verify import repeatability, resources, consistency

STAGE=ROOT/'.local/catalogPartsTrial'
DIRECT=ROOT/'verification/catalogOnly'
SOURCES=('Mode.h','Ordered.h','Decode.h','InlineGroups.h','Groups.inc','Resolve.inc',
         'LoadOverlays.inc','BuildStrings.inc','transform.py','provenance.py')


def checked():
    doc=json_load(DIRECT/'comparison.json')
    ref=json_load(OUT/'comparison.json')
    older=json_load(PREV/'comparison.json')
    require(payload(STAGE,json_load(STAGE/'before.json'))==doc['package'],'wrong launch sources')
    require(doc['resources']==ref['resources']==json_load(OUT/'build.json'),'wrong resource build')
    healthy(doc['health'],9,doc['restoration']['restored']['checked'])
    require(doc['package']['metadata_reader'] is False and
            all(r['metadata']['fast']==0 for r in doc['runs'][1:-1]),'disabled setting')
    for trial in (ref,doc):
        final=trial['restoration']['restored']
        require(final['lease_released'] and final['rootbuilder'] and not final['running'] and
                final['controls_verified']==30 and all(final['control'][n]==v['original']['sha']
                for n,v in doc['resources'].items()),'restoration')
        require(all(x['matches'] and x['loaded'] for x in trial['compatibility']) and
                trial['pg_errors']['errors']==older['pg_errors']['errors'],'load results')
        identities(trial)
    delta=json_load(OUT/'effect.json')
    for key in ('mo_to_ready','both',*(n[:-4] for n in CLIENTS)):
        require(len(delta[key]['pairs'])==3 and max(delta[key]['pairs'])<0,'resource result '+key)
    checks=repeatability(json_load(OUT/'study.json'))
    rows=doc['runs']
    require([r['label'] for r in rows]==['A1',*[f'B{i}' for i in range(1,8)],'A2']
            and doc['ordinary']==['B3','B4','B5'] and doc['profiled']==['B6','B7'],'run scope')
    require([r['proof']['age'] for r in rows[1:-1]]==list(range(7))
            and [r['proof']['full'] for r in rows[1:-1]]==[1]+[0]*6 and
            [r['shared']['mode'] for r in rows[1:-1]]==['check']*2+['use']*5,'first use')
    require([r['window']['fast'] for r in rows]==[0]+[1]*7+[0] and
            [r['resources']['mode'] for r in rows]==[0]+[2]*7+[0],'resource scope')
    consistency([*checks,resources(TRIAL/'B1'),*[r['resources'] for r in rows[1:-1]]])
    for r in rows:
        require(r['resources']==clients(STAGE/r['label']),'resource reports')
    for r in rows[1:-1]:
        require(r['pages']['data']['mode']==2 and not r['pages']['data']['spilled']
                and r['strings']['mode']==2 and not r['strings']['different']
                and r['buffers']['append']['fast'] and r['ordered']['fast'] and r['proof']['published']
                and not r['proof']['mismatch'] and 'diagnostic_fallback' not in r,'feature validation')
    for r in (rows[5],ref['runs'][-1]):
        require(r['navigation']['indices']==[0,1,0] and r['save']['frames']>200 and
                r['pages']['save']['mode']==r['strings']['save']['mode']==2,'save or navigation')
    logs=json_load(DIRECT/'dispatch.json')
    require(len(rows)==len(logs) and all(r['timeline']==segment(r,e) for r,e in zip(rows,logs)),'timing')
    require(max(r['seconds']['mo_to_ready'] for r in rows[3:6])<
            min(r['seconds']['mo_to_ready'] for r in (rows[0],rows[-1])),'timing outcome')
    return doc


def instructions(d,raw):
    text=raw.decode('utf8')
    start=text.index('**121차 개인용 시험판**')
    end=text.index('이전 버전의 추가 모듈',start)
    a,b=(d['groups'][key]['mo_to_ready']['mean'] for key in ('stock','warm'))
    times=[r['seconds']['mo_to_ready'] for r in d['runs']]
    intro=(
        '**126차 개인용 시험판**은 이 PC의 Steam 1.6.1170, MO2 2.5.2 조합에서 확인했다. '
        '활성 모드 4,404개와 데이터 플러그인 4,262개를 사용했다. MO2와 게임을 모두 종료한 뒤 같은 바로가기로 '
        'MO2가 시작된 시각부터 로딩 화면이 닫히고 SPS 입력 폴링이 확인될 때까지 쟀다. Windows 파일 캐시는 유지했다. '
        f'원래 팩 2회 평균 {a:.3f}초, 시험판 첫 실행 {times[1]:.3f}초, 두 번째 {times[2]:.3f}초, '
        f'일반 3회 평균 {b:.3f}초, 최단 {min(times[3:6]):.3f}초였다. 재부팅 직후와 다른 팩은 미검증이다.\n\n'
        '**두 모드의 변경**은 전체 구성인 tested에서만 적용한다. 기존 Photo Mode와 Floating Subtitles의 DLL을 검사하고 '
        'overwrite에서 해당 버전의 시험판 두 개를 우선한다. 오버레이 이미지를 최대 6개씩 병렬로 읽고 '
        '기존 순서대로 그래픽 자원을 만든다. 자막 표는 처음에 값을 하나만 저장하고 중복일 때 확장한다. '
        '대조 실행에서 같은 실행의 원래 표와 일치했다. 원래 자막 표의 확인값도 실행 간에 달라져 원인은 미확정이다. '
        '실제 대화, 촬영과 장시간 플레이, 실물 키보드 반응은 검증하지 않았다. Photo Mode의 로컬 빌드는 설치본과 런타임 의존성이 다르다.\n\n'
        '**MO2 추가 기능**에서 설정 미리 읽기를 제외했다. 125차 비교 중 게임이 뜨기 전 MO2에서 힙 손상이 감지됐다. '
        '별도 시험에서도 게임을 닫은 뒤 MO2에 같은 오류 코드가 기록됐다. 원인은 미확정이다. '
        '이번 9회에서는 두 프로세스의 응용 프로그램 오류 또는 응답 없음 이벤트를 찾지 못했다. '
        '드문 충돌을 배제할 수 없다. 개인 시험에만 사용하고 재배포하지 않는다.\n\n')
    text=(text[:start]+intro+text[end:]).replace('121차 본체의 46개','126차 본체의 49개').replace('파일 42개','파일 45개')
    text=text.replace('113차에서 확인한 StartupCatalog.zip을 그대로 포함한다.',
                      'StartupCatalog.zip은 목록 관리 플러그인 한 개만 설치한다.')
    require('113차에서 확인한 StartupCatalog.zip' not in text and '126차 본체의 49개' in text and '파일 45개' in text and 'SKSE 파일 11개만' in text,'manual')
    return text.encode('utf8')


def extend(meta,extra,build):
    entries=meta['payload']
    require(set(extra)=={*CLIENTS,FAST} and set(build)==set(CLIENTS) and
            not set(extra).intersection(entries),'client list changed')
    for name in CLIENTS:
        dep=build[name]['original']['sha']
        require(name not in meta['dependencies'] and name not in meta['required'] and
                extra[name]==build[name]['trial']['sha'] and extra[name]!=dep,'dependency '+name)
        meta['dependencies'][name]=dep
    for name,pin in extra.items():
        entries[name]=dict(sha=pin,layer='tested')
    meta['blocked']=sorted(set(meta['blocked'])|{REVIEW})
    require(set(meta['blocked']).isdisjoint(entries),'overlapping modes')


def single_catalog(paired):
    from startup.walkcache.build_addon import manager
    from startup.walkcache.addon import canonical, HELPER, TEMPLATE
    from startup.shareddirs.render_auto import script
    with ZipFile(BytesIO(paired)) as z:
        files=members(z)
    old=json.loads(files['catalog.json'])
    require(set(old['files'])=={HELPER,TEMPLATE,'metadata.py.txt'} and
            all(digest(files[n])==v for n,v in old['files'].items()) and
            files[TEMPLATE]==script(None),'previous catalog')
    from startup.shareddirs.key_parts import script as traced
    from startup.walkcache.build_addon import script_settings
    original=(STAGE/'held/StartupCatalog.py').read_bytes()
    opts=script_settings(original)
    files[TEMPLATE]=traced(None)
    require(files[TEMPLATE].replace(b'SETTINGS = None',b'SETTINGS = '+ascii(opts).encode('ascii'))==original,
            'trial catalog script changed')
    old['files'][TEMPLATE]=digest(files[TEMPLATE])
    del files['metadata.py.txt'],old['files']['metadata.py.txt']
    files['catalog.json']=canonical(old)
    code=manager(digest(files['catalog.json']))
    before=b'f.name.casefold().startswith(name)'
    require(code.count(before)==1,'catalog conflict check')
    code=code.replace(before,b"f.name.casefold().startswith((name, 'startupmetadata'))")
    compile(code,'catalog.py','exec')
    files['catalog.py']=code
    note=files['README.md'].decode('utf8')
    head,sep,rest=note.partition('## 추가로 확인할 점')
    require(sep and 'StartupMetadata.py' in rest,'previous README')
    head=head.replace('Catalog 113','Catalog 126').replace('113차','126차')
    head=head.replace('StartupCatalog.py와 StartupMetadata.py 두 파일','StartupCatalog.py 한 파일')
    require('StartupMetadata.py' not in head,'inaccurate catalog instructions')
    head+=('## 설정 미리 읽기 제외\n\n'
           '이 판은 StartupCatalog.py만 설치한다. 이전 버전의 StartupMetadata.py는 설치하지 않는다. '
           '이전 버전이 남아 있으면 그 버전의 복원 도구로 먼저 복구한다. '
           '125차에서 게임 시작 전 MO2가 비정상 종료됐다. 설정 조회 중 힙 손상이 감지됐으며 원인은 미확정이다.\n')
    files['README.md']=head.encode('utf8')
    require(not any('metadata' in n.lower() for n in files) and b'PairedInstall' not in code,'reader remains')
    raw=archive(files)
    with ZipFile(BytesIO(raw)) as z:require(members(z)==files,'mapper roundtrip')
    return raw


def kit(d):
    base=json_load(PREV/'package.json')
    path=DIST/base['archive']
    require(sha(path)==base['sha256'] and d['package']['base']==base,'base kit')
    with ZipFile(path) as z:files=members(z)
    meta=json.loads(files['manifest.json'])
    extra=measured_files(STAGE)
    extend(meta,extra,d['resources'])
    for name,pin in extra.items():
        raw=(STAGE/'held'/('exit-'+name)).read_bytes()
        require(digest(raw)==pin and 'payload/'+name not in files,'artifact '+name)
        files['payload/'+name]=raw
    target=d['package']['files']
    require(len(target)==49 and {k:v['sha'] for k,v in meta['payload'].items()}==target and
            {k[8:]:digest(v) for k,v in files.items() if k.startswith('payload/')}==target,'payload')
    files['StartupCatalog.zip']=single_catalog(files['StartupCatalog.zip'])
    with ZipFile(BytesIO(files['StartupCatalog.zip'])) as z:
        require_matching_vfs(files['payload/'+VFS],members(z))
    for key,(repo,tag) in PROJECTS.items():
        name=repo.split('/')[-1]
        source=BASE/(name+'-'+tag)
        require(d['resources'][key+'.dll']['commit']==tag,'source revision')
        license=(source/'LICENSE').read_bytes()
        require(b'MIT License' in license and b'powerofthree' in license,'license')
        files['licenses/'+name+'-MIT.txt']=license
    for name in SOURCES:
        files['source/resourcework/'+name]=(ROOT/'startup/resourcework'/name).read_bytes()
    files['source/resourcework/build.json']=(OUT/'build.json').read_bytes()
    files['README.md']=instructions(d,files['README.md'])
    raw=(json.dumps(meta,sort_keys=True,indent=2)+'\n').encode()
    old=base['manifest'].encode('ascii')
    require(digest(files['manifest.json'])==base['manifest'] and files['manage.py'].count(old)==1,'base pin')
    files['manifest.json']=raw
    files['manage.py']=files['manage.py'].replace(old,digest(raw).encode('ascii'))
    compile(files['manage.py'],'manage.py','exec')
    require(b'PairedInstall' not in files['manage.py'],'installer mismatch')
    return files


def pack():
    files=kit(checked())
    raw=archive(files)
    with ZipFile(BytesIO(raw)) as z:require(members(z)==files,'roundtrip')
    pin=digest(raw)
    path=DIST/('SkyrimStartup-AE1170-Personal-126-'+pin[:10]+'.zip')
    if not path.exists():write_once(path,raw)
    require(sha(path)==pin,'archive collision')
    result=dict(archive=path.name,size=len(raw),sha256=pin,manifest=digest(files['manifest.json']))
    proof=DIRECT/'package.json'
    if not proof.exists():write_once(proof,(json.dumps(result,indent=2)+'\n').encode())
    require(json_load(proof)==result,'existing package record differs')
    print(result)
    return path


if __name__=='__main__':pack()
