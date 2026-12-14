"""Private AE1170 build. Only package bytes actually run under the bench."""
from pathlib import Path
from statistics import mean
from startup.kit import unified
from startup.kit.manage import require, digest, sha, json_load

ROOT=Path(__file__).resolve().parents[2]
VER=ROOT/'verification/compilerLocal'
TRIAL=ROOT/'.local/compiledLocalTrial'
FLAG='SkyrimStartupReuse.fast'
UPDATED={'PGLite.dll','SkyrimStartupForms.dll','SkyrimStartupPixels.dll'}
CAPTURE=ROOT/'verification/compilerTraining/evidence.json'


def tested():
    result=json_load(VER/'comparison.json')
    runs=result['runs']
    captures=json_load(CAPTURE)
    check=result['restoration']['restored']
    require(check['lease_released'] and check['rootbuilder'] and not check['running']
            and check['controls_verified']==23 and check['test_files_absent']==59,'bench restoration')
    require([r['compiler']['fast'] for r in runs]==[1,1,0,1,1,0,0,1],'order')
    require([r['mapper']['mode'] for r in runs]==['CACHE']*2+['LOAD']*6,'list regeneration')
    require(len(result['compatibility'])==8 and all(c['matches'] and c['loaded']>0 for c in result['compatibility']),
            'SKSE / KID')
    require(runs[-1]['navigation']['indices']==[0,1,0] and runs[-1]['save']['frames']>200,'input and save')
    for i,r in enumerate(runs):
        require(r['storage']['fast']==r['training']['fast']==r['early']['fast']==r['patterns']['fast']==int(i>0)
                and r['metadata']['complete'] and r['training']['metrics']['different']==0
                and r['storage']['different']==0 and r['patterns']['raw']['mismatch']==0,'startup modes')
    for s in ('mo_to_ready','dispatch_elapsed'):
        base,opt=([r['seconds'][s] for r in runs[2:] if r['compiler']['fast']==k] for k in (0,1))
        require(mean(opt)<mean(base) and sum(b<a for a,b in zip(base,opt))>=2,'paired comparison '+s)
    clients={k:v['optimized'] for k,v in captures['proof'].items()}
    require(len(clients)==5 and all(r['compiler']['modules']==clients for r in runs if r['compiler']['fast']),
            'inconsistent training result')
    require(all(captures['proof'][k]['baseline']==result['plugins'][k] for k in clients),'reference builds')
    require(result['reset']['selection']=='baseline' and not result['reset']['fast'],'reset')
    return result,clients


def supplement(meta,files):
    meta,files=unified.supplement(meta,files)
    result,clients=tested()
    orig=meta['payload']
    require({k for k,h in result['plugins'].items() if orig[k]['sha']!=h}==UPDATED,'base changes')
    require(all(orig[k]['sha']==v for k,v in result['vfs'].items()),'VFS')
    for k in sorted(UPDATED|set(clients)):
        file=TRIAL/('compiler-B9' if k in clients else 'held')/k
        need=clients.get(k,result['plugins'][k])
        data=file.read_bytes()
        require(digest(data)==need,'untested DLL '+k)
        files['payload/'+k]=data
        orig[k]['sha']=need
    flag=(TRIAL/'held'/('B9-'+FLAG)).read_bytes()
    require(FLAG not in orig and digest(flag)==sha(TRIAL/'mode-fast'),'reuse mode')
    orig[FLAG]=dict(layer=orig['PGLite.dll']['layer'],sha=digest(flag))
    files['payload/'+FLAG]=flag
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupReuse.audit','ActiveStartupTraining.dll'})
    require(len(orig)==38 and set(orig).isdisjoint(meta['blocked'])
            and all(digest(files['payload/'+k])==v['sha'] for k,v in orig.items()),'payload')
    from io import BytesIO
    from zipfile import ZipFile
    with ZipFile(BytesIO(files['StartupCatalog.zip'])) as z:
        content={n:z.read(n) for n in z.namelist()}
    manual=content['README.md'].decode('utf8')
    require(manual.count('76차')>=2 and 'Startup Catalog 76' in manual,'catalog version')
    manual=manual.replace('76차','85차').replace('Startup Catalog 76','Startup Catalog 85')
    manual=manual.replace('원본 85차 시험판과 달리 이 보조 모듈은 다른 프로필에서 캐시 사용을 요청하지 않는다.',
                          '다른 프로필에서는 자동 목록 사용을 요청하지 않는다.')
    content['README.md']=manual.encode('utf8')
    files['StartupCatalog.zip']=unified.zipdata(content)
    with ZipFile(BytesIO(files['StartupCatalog.zip'])) as z:
        require(z.testzip() is None and {n:z.read(n) for n in z.namelist()}==content,'add-on')
    return meta,files

def guide(raw):
    s=unified.guide(raw).decode('utf8')
    validated,_=tested()
    runs=validated['runs']
    a,b=([r['seconds']['mo_to_ready'] for r in runs[2:] if r['compiler']['fast']==k] for k in (0,1))
    top=s.index('활성 모드 4,404개')
    end=s.index('**측정한 구성에는',top)
    intro=(
        f'**85차 개인용 시험판**은 활성 모드 4,404개와 데이터 플러그인 4,262개가 켜진 프로필에서 검사했다. '
        f'비교 대상은 82차의 메모리 재사용을 켠 기존 최적화판이다. 기존판 3회 평균 {mean(a):.3f}초, '
        f'이 파일 구성 3회 평균 {mean(b):.3f}초였다. 첫 준비 두 번은 {runs[0]["seconds"]["mo_to_ready"]:.3f}초와 '
        f'{runs[1]["seconds"]["mo_to_ready"]:.3f}초로 따로 측정했다. 10초대 목표에는 미달한다. '
        'MO2와 게임을 매번 완전히 종료한 뒤 MO2 프로세스 생성부터 로딩 메뉴 종료와 첫 입력 폴링 가운데 늦은 시점까지 측정했다. '
        'Windows 파일 캐시는 유지했다. PC를 켠 직후 속도와 다른 프로필의 효과는 확인하지 않았다.\n\n'
        '**69차와 이전 시험판에 포함한 Forms 0.1.0은 시작 중 종료 문제가 있어 사용을 보류한다.** '
        '이전 버전이 설치되어 있으면 그 버전의 복원 절차를 먼저 완료한다. 두 버전을 덮어 설치하지 않는다. '
        'Forms와 Pixels 0.1.2는 선택 기능 연결에 필요한 추가 공간을 줄였다. 로그에 idle이 기록되면 그 가속은 동작하지 않는다. '
        '76차의 MO2 폴더 처리와 경로 변환 개선을 유지한다. 82차의 빠른 메모리 재사용은 PGLite의 두 작업에만 한정한다.\n\n'
        '공개 소스가 있는 Faster Save and Startup Loading, PGLite, Open Animation Replacer, Keyword Item Distributor, Modex를 '
        '모드팩 반복 실행 기록에 맞춰 다시 컴파일했다. 실행 시 계측 모듈이나 컴파일 도구는 필요하지 않다. '
        '기동 경로를 우선한 빌드로, 시험 세이브 진입 이후의 장시간 안정성과 게임 중 성능은 추가 확인이 필요하다. '
        '기동 시간과 이 ZIP은 이 프로필용 실험 결과다. 외부 재배포용이 아니다.\n\n')
    s=s[:top]+intro+s[end:]
    s=s.replace('76차 본체의 37개','85차 본체의 38개').replace('SKSE 파일 33개','SKSE 파일 34개')
    s=s.replace('SKSE 파일 9개만','SKSE 파일 10개만')
    s=s.replace('초기 CPU 배정을 원치 않으면 49차 압축을 별도로 사용한다. 두 패키지를 겹쳐 설치하지 않는다.',
                '초기 CPU 배정을 원치 않으면 전체 조합을 적용하지 않는다.')
    s=s.replace('메뉴 방향키와 기존 시험 세이브 진입, HUD와 플레이어 상태는 확인했다.',
                '시험 도구를 통한 메뉴 선택 이동과 기존 시험 세이브 진입, HUD와 플레이어 상태를 확인했다. 실물 키보드 조작은 검증하지 않았다.')
    s=s.replace('\r\n','\n')
    require('SKSE 파일 10개만' in s and '49차 압축' not in s,'partial kit')
    require('85차 본체의 38개' in s and '파일 34개' in s and 'StartupCatalog.zip' in s,'new guide totals')
    return s.encode('utf8')
