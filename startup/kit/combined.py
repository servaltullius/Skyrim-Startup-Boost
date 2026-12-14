"""69th local kit. Reuse the tested catalog installer verbatim, with its own undo."""
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from startup.kit.manage import sha,digest,json_load,require
from startup.kit import placed
from startup.walkcache.build_addon import package_inputs,build_data

ROOT=Path(__file__).resolve().parents[2]
TRIAL=ROOT/'.local/combinedLoadTrial'
VER=ROOT/'verification/jointLoad'
STOCK='PGLite.dll'


def archive():
    d=json_load(VER/'comparison.json')
    original=json_load(TRIAL/'before.json')
    require(d['restoration']['restored']['lease_released'] and not d['blocks'],'wrong variant')
    require(d['plugins']==original['plugins'] and
            d['vfs']=={k:v['sha'] for k,v in original['B'].items()},'trial inputs changed')
    runs=d['runs']
    require([x['joint']['fast'] for x in runs]==[0,0,0,1,1,0,0,1],'run order')
    require([x['mapper']['mode'] for x in runs]==['CACHE','CACHE','off','LOAD','LOAD','off','off','LOAD'],
            'catalog order')
    require(runs[0]['training']['metrics']['checked']>0 and runs[0]['patterns']['raw']['checked']>0,'audit')
    for r in runs:
        require(r['joint']['fast']==r['early']['fast']==r['training']['fast']==r['patterns']['fast']
                and r['early']['before']==r['early']['restored'] and not r['patterns']['raw']['mismatch']
                and not r['training']['metrics']['different'],'rejected launch')
        if r['joint']['fast']:
            require(r['mapper']['check_seconds']>0 and r['patterns']['raw']['reused']>0 and
                    r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],'comparison coverage')
    require(runs[-1]['navigation']['indices']==[0,1,0] and runs[-1]['save']['frames']>200,'no in-game test')
    base,fast=([r['seconds']['mo_to_ready'] for r in runs[2:] if r['joint']['fast']==flag] for flag in (0,1))
    require(0<mean(fast)<mean(base) and sum(b<a for a,b in zip(base,fast))>=2,'inconclusive')
    return d,original,base,fast


def supplement(meta,files):
    meta,files=placed.supplement(meta,files)
    r,o,_,_=archive()
    require(meta['prior']=={k:v['sha'] for k,v in o['A'].items()} and
            meta['runtime']==o['control']['SkyrimSE.exe'] and meta['mo2']==o['control']['ModOrganizer.exe'],
            'wrong baseline')
    tested={**r['vfs'],**r['plugins']}
    flag=TRIAL/'mode-fast'
    extra=('ActiveStartup.fast','SkyrimStartupPatterns.fast','SkyrimStartupIni.fast')
    for name in ('OARStartup.fastAhead','SkyrimStartupBulk.fast','SkyrimStartupPlacement.fast',*extra):
        labels=('B6','B9') if name in extra else ('B9',)
        require(all(sha(TRIAL/'held'/(tag+'-'+name))==sha(flag) for tag in labels),name)
        tested[name]=sha(flag)
    tested['SkyrimStartupPixels.fast']=sha(flag)
    old=meta['payload']
    require(set(tested)-set(old)=={STOCK,'ActiveStartup.dll',*extra} and not set(old)-set(tested)
            and {k for k in old if old[k]['sha']!=tested[k]}=={'SkyrimLoadTrace.dll'},'unexpected binaries')
    for k in (STOCK,'SkyrimLoadTrace.dll','ActiveStartup.dll',*extra):
        path=flag if k in extra else TRIAL/'candidate'/k
        require(sha(path)==tested[k],k)
        old[k]=dict(layer='core' if k=='SkyrimLoadTrace.dll' else 'tested',sha=tested[k])
        files['payload/'+k]=path.read_bytes()
    meta['dependencies'][STOCK]=o['control'][STOCK]
    require(meta['dependencies'][STOCK]!=tested[STOCK],'unexpected PG source')
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupIni.audit','SkyrimStartupPatterns.audit',
        'SkyrimStartupPlacement.separate','SkyrimStartupPlacement.handoff','SkyrimStartupPlacement.separateMain',
        'SkyrimStartupBlocks.dll','SkyrimStartupStrings.fast','SkyrimStartupStrings.audit'})
    require(set(meta['blocked']).isdisjoint(tested) and len(tested)==36,'overlap')
    require({k:v['sha'] for k,v in old.items()}==tested and
            all(digest(files['payload/'+k])==h for k,h in tested.items()),'incomplete kit')
    for sub in ('LICENSE','external/nifly/LICENSE','external/CommonLibSSE-NG/licenses/LICENSE-MIT.txt',
                'external/CommonLibSSE-NG/licenses/LICENSE-hde64.txt'):
        files['licenses/PGPatcher/'+sub]=(ROOT/'.local/pg59'/sub).read_bytes()
    catalog=json_load(ROOT/'verification/mapper/package.json')
    path=ROOT/'dist'/catalog['archive']
    require(sha(path)==catalog['sha256'],'catalog kit changed')
    inputs=package_inputs(TRIAL)
    expected=build_data(inputs,(ROOT/'.local/Inventory63.exe').read_bytes())
    with ZipFile(path) as z:
        require(z.testzip() is None and set(z.namelist())==set(expected)|{'README.md'} and
                all(z.read(k)==v for k,v in expected.items()),'catalog distribution mismatch')
    files['StartupCatalog.zip']=path.read_bytes()
    return meta,files


def guide(raw):
    s=placed.guide(raw).decode('utf8')
    result,_,base,fast=archive()
    x,y=[r['seconds']['mo_to_ready'] for r in result['runs'][:2]]
    count=sum(b<a for a,b in zip(base,fast))
    start=s.index('60차 실게임 시험에서')
    end=s.index('게임 초기화 중 여유',start)
    text=(f'같은 프로필에서 60차 기능만 켠 세 번의 평균은 {mean(base):.3f}초, 69차 기능과 자동 목록을 모두 켠 세 번의 평균은 '
          f'{mean(fast):.3f}초였다. 세 쌍 중 {count}쌍에서 빨라졌고 최단은 {min(fast):.3f}초였다. '
          f'목록을 처음 만드는 두 차례는 {x:.3f}초와 {y:.3f}초였다. 첫 회는 셰이더 준비와 전수 검사도 포함했다. '
          '매번 MO2와 게임이 종료된 상태에서 MO2 프로세스 생성부터 로딩 화면이 내려가고 입력 처리가 준비될 때까지 측정했다. '
          'Windows 파일 캐시는 비우지 않았다. 10초대 목표에는 도달하지 못했다.\n\n'
          '**측정한 구성에는 별도 폴더에 설치하는 자동 목록 기능이 포함된다.** 아래 기본 절차 1~3번을 먼저 진행한다. '
          '그다음 동봉한 StartupCatalog.zip을 MO2 외부의 다른 빈 폴더에 풀고 그 폴더에서 검사.cmd와 적용.cmd를 차례로 실행한다. '
          '추가 기능 안내의 60차 본체는 이 69차 한 개로 대체한다. 이전 본체나 추가 기능을 겹쳐 설치하지 않는다. '
          '기존 CRDW AE 1.1.5와 시험한 설정이 필요하다. 같은 구성으로 두 번 시작하고 정상 종료하면 세 번째 시작부터 재사용할 수 있다. '
          '복원 시에는 **추가 기능의 복원.cmd를 먼저** 실행하고 본체의 복원.cmd를 실행한다. '
          '추가 기능은 선택한 프로필에만 적용되며 복원해도 별도 목록과 실행 기록을 보존한다. 이번 구성의 목록 두 세대는 약 114.5 MiB다.\n\n'
          '게임 초기 코어 배정 시점을 앞당겼고 게임의 두 프로필 INI를 원래 경로로 읽는다. '
          '일치하는 숫자 설정과 작은 파일에서 누락 여부를 확인해 추가 조회를 줄인다. '
          'PGLite는 경로별 규칙 판정을 병렬로 실행하고 원래 순서대로 반영한다. 원본 PGLite의 해시를 확인한다. '
          '실행 도중에 파일을 바꾸는 환경, 다른 CPU와 다른 모드팩에서 같은 결과가 나오는지는 확인하지 못했다.\n\n')
    s=s[:start]+text+s[end:]
    s=s.replace('60차 가속 실행에 쓴 31개','69차 본체의 36개').replace('SKSE 파일 27개','SKSE 파일 32개')
    s=s.replace('기존 SKSE 바로가기로 시작한다.', '자동 목록까지 적용할 때는 해당 설치도 마친 뒤 기존 SKSE 바로가기로 시작한다.')
    s=s.replace('전에 **복원.cmd**를 실행한다.', '전에 추가 기능부터 복원하고 본체의 **복원.cmd**를 실행한다.')
    s+='\n- [PGLite 2.5.0](https://github.com/hakasapl/PGPatcher/tree/c72cfc6fef0bf34bacca5d66a7d873be3f081566) 기반 개인용 변경. 원본과 동일한 설정 파일이 필요하다.\n'
    require('파일 32개' in s and '36개' in s and 'StartupCatalog.zip' in s,'guide totals')
    return s.encode('utf-8')
