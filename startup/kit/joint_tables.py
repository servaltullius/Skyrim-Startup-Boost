"""Construct an independent local kit from a verified 97 archive and a restored joint trial."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.kit.manage import digest,sha,write_once,require,json_load
from startup.walkcache.build_addon import archive
from startup.meta.build_paired import paired_data,require_matching_vfs
from startup.shareddirs.render_auto import script
from startup.jointtables.direct import payload,CHANGED,EXTRA
from startup.jointtables.verify import identities,stats
from startup.stacks.elapsed import segment

STAGE=ROOT/'.local/catalogReadyTrial'
DIRECT=ROOT/'verification/catalogReady'
PREVIOUS=ROOT/'verification/jointtables'
ORIGINAL=ROOT/'verification/referencePages'
DIST=ROOT/'dist'
VFS='usvfs_x64.dll'


def tested():
    ref=json_load(PREVIOUS/'comparison.json')
    identities(ref)
    ab=ref['runs']
    actual=stats(ab[2:])
    stored=json_load(PREVIOUS/'effect.json')
    require(all(stored[k]==z for k,z in actual.items()) and
            all(max(stored[name]['pairs'])<0 for name in
                ('mo_to_ready','map_seconds','pg_total','time_before_listeners','time_listeners')),
            'joint comparison was inconclusive')
    require(all(x['shared']['match'] for x in ab[:2]) and
            all(ab[0]['buffers']['plan'][k]==ab[1]['buffers']['plan'][k] for k in
                ('records','links','members','values','digest')) and
            not ab[0]['strings']['different'] and ab[0]['strings']['verified']==ab[0]['strings']['probes']>0 and
            all(x['shared']['fast']==x['strings']['fast']==x['buffers']['fast'] for x in ab[2:]),
            'missing component evidence')
    direct=json_load(DIRECT/'comparison.json')
    require(payload(STAGE,json_load(STAGE/'before.json'))==direct['package'],'different tested setup')
    for d in (ref,direct):
        restored=d['restoration']['restored']
        require(restored['lease_released'] and restored['rootbuilder'] and not restored['running'] and
                restored['controls_verified']==26 and d['pg_errors']['errors']==ref['pg_errors']['errors'] and
                all(r['matches'] and r['loaded']>0 for r in d['compatibility']),'restore or compatibility')
        identities(d)
    rows=direct['runs']
    require([x['label'] for x in rows]==['A1',*[f'B{i}' for i in range(1,8)],'A2'] and
            direct['ordinary']==['B3','B4','B5'] and direct['profiled']==['B6','B7'],'comparison')
    require([x['shared']['mode'] for x in rows[1:-1]]==['check']*2+['use']*5 and
            all(x['shared']['match'] for x in rows[1:3]) and
            all(x['shared']['used'] for x in rows[3:8]),'automatic inventory')
    for r in rows[1:-1]:
        require(r['pages']['data']['mode']==2 and not r['pages']['data']['spilled'] and
                r['strings']['mode']==2 and not r['strings']['different'] and r['buffers']['append']['fast']
                and 'diagnostic_fallback' not in r,'inactive component')
    for r in (rows[5],ab[-1]):
        require(r['navigation']['indices']==[0,1,0] and r['save']['frames']>200 and
                r['pages']['save']['mode']==r['strings']['save']['mode']==2,'save or navigation')
    stamps=json_load(DIRECT/'dispatch.json')
    require(len(stamps)==len(rows) and all(r['timeline']==segment(r,ev)
            for r,ev in zip(rows,stamps)),'measurement proof')
    require(max(x['seconds']['mo_to_ready'] for x in rows[3:6])<
            min(x['seconds']['mo_to_ready'] for x in (rows[0],rows[-1])),'stock comparison')
    return direct


def members(z):
    require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'bad package')
    for name in z.namelist():
        require(not name.startswith('/') and ':' not in name and '\\' not in name and
                not {'','.','..'}.intersection(name.split('/')),'unsafe member')
    return {name:z.read(name) for name in z.namelist()}


def addon(d,raw,binary):
    with ZipFile(BytesIO(raw)) as z:
        old=members(z)
    controls=d['restoration']['restored']['control']
    tested_files={k:controls[k] for k in ('SkyrimSE.exe','ModOrganizer.exe','CRDW.dll','CRDW.ini')}
    tested_files[VFS]=digest(binary)
    data=paired_data(tested_files,(ROOT/'.local/Inventory63.exe').read_bytes(),catalog_template=script(None))
    require(set(old)==set(data)|{'README.md'} and all(old[k]==v for k,v in data.items()
              if k not in ('catalog.py','catalog.json','catalog.py.txt')),'unrelated change in addon')
    require_matching_vfs(binary,data)
    guide=old['README.md'].decode('utf8').replace('89차','113차').replace('Startup Catalog 89','Startup Catalog 113')
    guide=guide.replace('## 적용\n','## 폴더 목록 확인\n\n'
        '같은 프로필에서 두 번 생성한 목록과 조사한 폴더가 일치해야 세 번째 실행부터 같은 실행 안에서 '
        'MO2가 미리 조사한 폴더 정보를 활용한다. 목록과 설정이 바뀌거나 파일 변경 여부를 확인할 수 없으면 '
        '독립 조사 또는 원래 로딩을 사용한다. MO2를 켠 채로 모드 구성이나 파일을 편집하는 상황은 성능 시험에서 제외했다. '
        '이 버전에 동봉한 본체의 USVFS와 함께 사용한다.\n\n## 적용\n',1)
    require('## 폴더 목록 확인' in guide and '89차' not in guide,'addon instructions')
    data['README.md']=guide.encode('utf8')
    result=archive(data)
    with ZipFile(BytesIO(result)) as z:require(members(z)==data,'nested archive mismatch')
    return result

def instructions(d,raw):
    s=raw.decode('utf8')
    pos=s.index('**97차 개인용 시험판**')
    end=s.index('**69차와 이전 시험판',pos)
    rows=d['runs']
    a=d['groups']['stock']['mo_to_ready']['mean']
    b=d['groups']['warm']['mo_to_ready']['mean']
    first,second=[r['seconds']['mo_to_ready'] for r in rows[1:3]]
    message=(
        '**113차 개인용 시험판**은 이 PC의 Steam 1.6.1170과 MO2 2.5.2 조합을 대상으로 한다. '
        '활성 모드 4,404개와 데이터 플러그인 4,262개를 그대로 뒀다. 원본에는 기존 단축 모드가 포함된다. '
        f'기존 두 번 평균 {a:.3f}초, 이 조합 첫 실행 {first:.3f}초, 두 번째 {second:.3f}초, 일반 세 번 평균 {b:.3f}초였다. '
        'MO2와 게임을 닫은 상태에서 시작했다. Windows 파일 캐시는 유지했다. 시작은 MO2 생성, 끝은 로딩 화면 종료와 SPS의 첫 입력 확인 중 늦은 시각이다. '
        '10초대에는 도달하지 못했다. 재부팅 직후와 다른 모드팩, 장시간 플레이는 확인하지 못했다.\n\n'
        '**실험용이며 모든 프로필에 영향을 준다.** 이전 추가 기능과 본체를 해당 버전의 절차대로 순서대로 복원한 후 사용한다. '
        '이전 실험 중 101차와 104차 예비 실행에서 각각 한 차례 시작이 진행되지 않아 시험 게임을 강제 종료했다. '
        '각각 스레드 사이의 순환 대기와 장면 설정을 처리하는 스레드의 정체가 관측됐다. '
        '두 현상의 원인과 이 버전에 미치는 영향은 확인되지 않았다. 시험 프로필과 백업한 세이브로 먼저 확인한다.\n\n'
        '97차에 추가한 변경은 폴더 조사 공유, 문자열 색인 공유, 레코드 목록 복사 감소다. '
        '문자열 색인에 할당한 공간은 128MiB에서 64MiB로 줄었다. 레코드 목록의 보유 용량은 이 팩에서 약 7MiB 늘었다. '
        '전체 게임의 메모리 사용량 차이는 측정하지 않았다. 108차의 파일명 변환과 112차의 진단 코드는 제외했다.\n\n'
        'Engine Fixes 7.0.20에 폼 조회 변경을 적용한 개인 실험본을 포함한다. tested 모드에서만 선택된다. '
        '원래 모드와 설정을 유지하고 별도 모드로 중복 설치하지 않는다. 원본 DLL, 설정, 사전 로드 파일이 시험한 것과 다르면 중단한다. '
        '폼 ID 표의 가변 부분은 192MiB가 상한이다. 할당에 실패한 범위는 기존 조회로 돌아간다. '
        '89차 초안 중 끝자리가 79149C8553인 파일은 사용하지 않는다.\n\n')
    result=(s[:pos]+message+s[end:]).replace('97차 본체의 41개','113차 본체의 43개').replace('파일 37개','파일 39개')
    require('113차 본체의 43개' in result and '파일 39개' in result and 'StartupCatalog.zip' in result and
            'SKSE 파일 11개만' in result and '97차 본체' not in result,'manual counts')
    return result.encode('utf8')


def kit(d):
    previous=json_load(ORIGINAL/'package.json')
    path=DIST/previous['archive']
    require(sha(path)==previous['sha256'] and d['package']['base']==previous,'base kit')
    with ZipFile(path) as z:files=members(z)
    meta=json.loads(files['manifest.json'])
    entries=meta['payload']
    require(len(entries)==41 and set(EXTRA).isdisjoint(entries),'previous files')
    target=d['package']['files']
    for name in (*CHANGED,*EXTRA):
        origin=STAGE/('candidate' if name==VFS else 'held')/(('B9-' if name in EXTRA else '')+name)
        data=origin.read_bytes()
        require(digest(data)==target[name],'artifact changed '+name)
        if name in EXTRA:
            entries[name]=dict(sha=target[name],layer='tested')
        else:
            require(entries[name]['sha']!=target[name],'unchanged module')
            entries[name]['sha']=target[name]
        files['payload/'+name]=data
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupGroups.audit','SkyrimStartupSharedStrings.audit',
        'SkyrimStartupEntries.audit','SkyrimStartupEntries.fast','SkyrimStartupSchedule.dll','SkyrimStartupSchedule.fast'})
    require(len(entries)==43 and {k:v['sha'] for k,v in entries.items()}==target and
            {k.removeprefix('payload/'):digest(v) for k,v in files.items() if k.startswith('payload/')}==target and
            set(meta['blocked']).isdisjoint(target),'unverified payload')
    files['StartupCatalog.zip']=addon(d,files['StartupCatalog.zip'],files['payload/'+VFS])
    files['README.md']=instructions(d,files['README.md'])
    sources={'sharedstrings':['ExactIndex.h','prepare.py','build_profile.py'],
             'buffers':['Groups.h','GroupsAudit.h','prepare_groups.py','build_groups.py'],
             'shareddirs':['Watch.h','Collect.inl','Snapshot.inl','prepare.py','candidate.py','auto.py','render_auto.py']}
    for folder,names in sources.items():
        for name in names:
            files['source/'+folder+'/'+name]=(ROOT/'startup'/folder/name).read_bytes()
    files['source/README.txt']=(
        'For this local experiment only. The included changes refer to the local startup project,\r\n'
        'which also contains the prior changes and the pinned upstream checkouts. See README.md\r\n'
        'for upstream projects and licenses. Do not redistribute this personal build.\r\n').encode()
    raw=(json.dumps(meta,sort_keys=True,indent=2)+'\n').encode('utf8')
    old=previous['manifest'].encode('ascii')
    require(digest(files['manifest.json'])==previous['manifest'] and files['manage.py'].count(old)==1,'old manifest')
    files['manifest.json']=raw
    files['manage.py']=files['manage.py'].replace(old,digest(raw).encode('ascii'))
    compile(files['manage.py'],'manage.py','exec')
    return files


def pack():
    data=kit(tested())
    blob=archive(data)
    with ZipFile(BytesIO(blob)) as z:require(members(z)==data,'archive')
    pin=digest(blob)
    path=DIST/('SkyrimStartup-AE1170-Personal-113-'+pin[:10]+'.zip')
    if not path.exists():write_once(path,blob)
    require(sha(path)==pin,'archive collision')
    result=dict(archive=path.name,size=len(blob),sha256=pin,manifest=digest(data['manifest.json']))
    proof=DIRECT/'package.json'
    if not proof.exists():write_once(proof,(json.dumps(result,indent=2)+'\n').encode())
    require(json_load(proof)==result,'existing package record differs')
    print(result)
    return path


if __name__=='__main__':pack()
