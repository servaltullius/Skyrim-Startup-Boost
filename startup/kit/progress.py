"""Construct an independent local kit from a verified 113 archive and measured progress trial."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
import json,sys
ROOT=Path(__file__).resolve().parents[2]
# Executing by filename puts kit/branches.py ahead of startup/branches/.
if not __package__ and sys.path and Path(sys.path[0]).resolve()==Path(__file__).resolve().parent:
    sys.path.pop(0)
sys.path.insert(0,str(ROOT))
from startup.kit.manage import digest,sha,write_once,require,json_load
from startup.walkcache.build_addon import archive
from startup.meta.build_paired import require_matching_vfs
from startup.kit.joint_tables import members
from startup.progress.direct import payload,CHANGED,EXTRA
from startup.progress.verify import NAME,INI,DLL
from startup.receipt.verify import identities
from startup.stacks.elapsed import segment

STAGE=ROOT/'.local/fullProgressTrial'
DIRECT=ROOT/'verification/completeProgress'
PREVIOUS=ROOT/'verification/progress'
ORIGINAL=ROOT/'verification/catalogReady'
DIST=ROOT/'dist'
VFS='usvfs_x64.dll'


def tested():
    doc=json_load(DIRECT/'comparison.json')
    ref=json_load(PREVIOUS/'comparison.json')
    require(payload(STAGE,json_load(STAGE/'before.json'))==doc['package'],'wrong package')
    for trial in (doc,ref):
        restored=trial['restoration']['restored']
        require(restored['lease_released'] and restored['rootbuilder'] and not restored['running']
                and restored['controls_verified']==28 and restored['control'][NAME+'.dll']==DLL and
                restored['control'][NAME+'.ini']==INI and trial['pg_errors']['errors']==ref['pg_errors']['errors'] and
                all(r['matches'] and r['loaded']for r in trial['compatibility']),'restore or compatibility')
        identities(trial)
    rows=doc['runs']
    require([x['label']for x in rows]==['A1',*[f'B{i}'for i in range(1,8)],'A2'] and
            doc['ordinary']==['B3','B4','B5'] and doc['profiled']==['B6','B7'],'comparison')
    require(all(all(v<0 for v in json_load(PREVIOUS/'effect.json')[k]['pairs']) for k in
                ('mo_to_ready','work','observed')),'progress experiment')
    require([r['proof']['age'] for r in rows[1:-1]]==list(range(7)) and
            [r['proof']['full'] for r in rows[1:-1]]==[1]+[0]*6 and
            [r['window']['fast']for r in rows]==[0]+[1]*7+[0],'mixed state')
    require(all(r['window']['coverage']==rows[0]['window']['coverage']for r in rows),'generator changed')
    require([x['shared']['mode']for x in rows[1:-1]]==['check']*2+['use']*5 and
            all(x['shared']['match'] for x in rows[1:3]) and all(x['shared']['used']for x in rows[3:8]),
            'automated inventory')
    for r in rows[1:-1]:
        require(r['pages']['data']['mode']==2 and not r['pages']['data']['spilled'] and
                r['strings']['mode']==2 and not r['strings']['different'] and r['buffers']['append']['fast'] and
                r['ordered']['fast'] and r['proof']['published'] and not r['proof']['mismatch'] and
                'diagnostic_fallback' not in r,'component unavailable')
    for r in (rows[5],ref['runs'][-1]):
        require(r['navigation']['indices']==[0,1,0] and r['save']['frames']>200 and
                r['pages']['save']['mode']==r['strings']['save']['mode']==2,'save or navigation')
    stamps=json_load(DIRECT/'dispatch.json')
    require(len(stamps)==len(rows) and all(r['timeline']==segment(r,ev)
            for r,ev in zip(rows,stamps)),'measurement proof')
    require(max(x['seconds']['mo_to_ready'] for x in rows[3:6])<
            min(x['seconds']['mo_to_ready'] for x in (rows[0],rows[-1])),'stock comparison')
    return doc


def instructions(d,raw):
    s=raw.decode('utf8')
    pos=s.index('**113차 개인용 시험판**')
    end=s.index('**실험용이며 모든 프로필에 영향을 준다.**',pos)
    rows=d['runs']
    a=d['groups']['stock']['mo_to_ready']['mean']
    b=d['groups']['warm']['mo_to_ready']['mean']
    first,second=[r['seconds']['mo_to_ready']for r in rows[1:3]]
    fastest=min(r['seconds']['mo_to_ready']for r in rows[3:6])
    message=(
        '**121차 개인용 시험판**은 검증한 PC의 Steam 1.6.1170과 MO2 2.5.2 구성용이다. '
        '활성 모드 4,404개와 데이터 플러그인 4,262개를 유지했다. 기존 단축 모드를 켠 원래 팩 두 번과 비교했다. '
        f'원래 팩 평균 {a:.3f}초, 시험판 첫 실행 {first:.3f}초, 두 번째 {second:.3f}초, 일반 세 번 평균 {b:.3f}초, 최단 {fastest:.3f}초였다. '
        '시작 전에 매번 MO2와 게임 모두 종료했다. MO2 생성부터 로딩 화면 종료와 SPS 입력 폴링 확인까지다. '
        'Windows 파일 캐시는 유지했다. 10초대에는 도달하지 못했다. 재부팅 직후와 다른 팩, 장시간 플레이 및 실물 키보드 반응은 확인하지 않았다.\n\n'
        '이전 버전의 추가 모듈과 본체를 각 버전의 안내대로 복원하고 검사한다. 기본 tested에서 '
        'PGLite 경로 정렬과 KID 부분 문자열 검색, Modex 파일 검증을 추가했다. '
        '활성 입력 파일 전체와 순서, 프로그램 버전과 이전 확인 기록을 대조하고 매번 새로 읽는 표본을 바꾼다. '
        '기록이 사라지거나 입력이 바뀌면 다시 전수 대조한다. 일반 실행의 표와 계산 결과는 실행할 때마다 새로 만든다. '
        '113차에서 확인한 StartupCatalog.zip을 그대로 포함한다. 118차의 Root Builder 소스 수정은 포함하지 않는다.\n\n'
        '**진행 창**은 Faster Cell Lookup 1.7.2의 원본 DLL과 INI를 검사한 후 overwrite의 설정으로 끈다. '
        '셀 가속과 표 검증은 유지된다. 이미 표가 준비된 상태에서 시험했다. 최초 생성이 필요한 사용자에게도 진행 창이 보이지 않게 된다. '
        '첫 표 생성을 원래 모드로 마친 뒤 적용할 수 있다. 원래 모드 폴더를 수정하지 않는다. core와 vfs에는 이 설정이 없다.\n\n')
    s=(s[:pos]+message+s[end:]).replace('113차 본체의 43개','121차 본체의 46개').replace('파일 39개','파일 42개')
    require('121차 본체의 46개' in s and '파일 42개' in s and 'SKSE 파일 11개만' in s,'manual counts')
    return s.encode('utf8')


def kit(d):
    previous=json_load(ORIGINAL/'package.json')
    path=DIST/previous['archive']
    require(sha(path)==previous['sha256'] and d['package']['base']==previous,'base kit')
    with ZipFile(path) as z:files=members(z)
    meta=json.loads(files['manifest.json'])
    entries=meta['payload']
    require(len(entries)==43 and set(EXTRA).isdisjoint(entries),'previous files')
    target=d['package']['files']
    for name in (*CHANGED,*EXTRA):
        prefix='restore-' if name==NAME+'.ini' else ('B9-' if name in EXTRA else '')
        origin=STAGE/'held'/(prefix+name)
        data=origin.read_bytes()
        require(digest(data)==target[name],'artifact changed '+name)
        if name in EXTRA:
            entries[name]=dict(sha=target[name],layer='tested')
        else:
            require(entries[name]['sha']!=target[name],'unchanged module')
            entries[name]['sha']=target[name]
        files['payload/'+name]=data
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupProof.audit','SkyrimStartupOrdered.audit'})
    original=(STAGE/'default.ini').read_bytes()
    require(digest(original)==INI and
            files['payload/'+NAME+'.ini']==original.replace(b'ShowProgressWindow=1',b'ShowProgressWindow=0'),
            'unexpected setting change')
    meta['dependencies'].update({NAME+'.ini':INI,NAME+'.dll':DLL})
    require(len(entries)==46 and {k:v['sha']for k,v in entries.items()}==target and
            {k.removeprefix('payload/'):digest(v)for k,v in files.items()if k.startswith('payload/')}==target
            and set(meta['blocked']).isdisjoint(target),'unverified payload')
    with ZipFile(BytesIO(files['StartupCatalog.zip']))as z:
        require_matching_vfs(files['payload/'+VFS],members(z))
    files['README.md']=instructions(d,files['README.md'])
    sources={'ordered':['Order.h','OrderedMode.h','prepare.py','build.py'],
             'receipt':['Proof.h','Assurance.inl','build.py'],
             'compiler':['replace_units.py','rebuild.py']}
    for folder,names in sources.items():
        for name in names:
            files['source/'+folder+'/'+name]=(ROOT/'startup'/folder/name).read_bytes()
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
    path=DIST/('SkyrimStartup-AE1170-Personal-121-'+pin[:10]+'.zip')
    if not path.exists():write_once(path,blob)
    require(sha(path)==pin,'archive collision')
    result=dict(archive=path.name,size=len(blob),sha256=pin,manifest=digest(data['manifest.json']))
    proof=DIRECT/'package.json'
    if not proof.exists():write_once(proof,(json.dumps(result,indent=2)+'\n').encode())
    require(json_load(proof)==result,'existing package record differs')
    print(result)
    return path


if __name__=='__main__':pack()
