"""Build a local-only extension of the tested 85 kit from a restored trial."""
from io import BytesIO
from pathlib import Path
from statistics import mean
from zipfile import ZipFile
from startup.kit import compiled
from startup.kit.manage import require,digest,sha,json_load

ROOT=Path(__file__).resolve().parents[2]
VER=ROOT/'verification/physicalBranches'
TRIAL=ROOT/'.local/physicalBranchesTrial'
FLAG='SkyrimStartupBranches.fast'
VFS='usvfs_x64.dll'


def tested():
    o=json_load(VER/'comparison.json')
    restored=o['restoration']['restored']
    require(restored['lease_released'] and restored['rootbuilder'] and not restored['running'] and
            restored['controls_verified']==23 and restored['test_files_absent']==61,'trial not restored')
    runs=o['runs']
    require([r['branch']['mode'] for r in runs]==[1,2,0,2,2,0,0,2] and
            [r['mapper']['mode'] for r in runs]==['CACHE']*2+['LOAD']*6,'order')
    require(len(o['compatibility'])==len(runs) and all(r['loaded']>0 and r['matches'] for r in o['compatibility']),
            'SKSE or KID')
    for i,r in enumerate(runs):
        a=r['branch']
        require(a['armed']==int(a['mode']>0) and a['pending']==a['different']==a['failed']==0 and
                a['used']+a['checked']==a['game']+a['data'] and (a['used']>0)==(a['mode']==2) and
                (a['checked']>0)==(a['mode']>0) and a['fast']==int(a['mode']==2),'branch')
        require(r['metadata']['complete'] and r['storage']['fast']==r['training']['fast']==
                r['early']['fast']==r['patterns']['fast']==int(i>0) and r['training']['metrics']['different']==0
                and r['storage']['different']==0 and r['patterns']['raw']['mismatch']==0,'other modes')
    require(runs[-1]['navigation']['indices']==[0,1,0] and runs[-1]['save']['frames']>200,'input and save')
    for name in ['mo_to_ready','data_to_menu']:
        base,fast=([r['seconds'][name] for r in runs[2:] if r['branch']['fast']==k] for k in (0,1))
        require(mean(fast)<mean(base) and sum(b<a for a,b in zip(base,fast))>=2,'paired gain '+name)
    return o


def supplement(meta,files):
    meta,files=compiled.supplement(meta,files)
    o=tested()
    orig=meta['payload']
    require(all(orig[k]['sha']==h for k,h in o['plugins'].items()),'other plugin changed')
    require({k for k,h in o['vfs'].items() if orig[k]['sha']!=h}=={VFS},'VFS differences')
    for k,h in o['vfs'].items():
        require(sha(TRIAL/'candidate'/k)==h,'trial module '+k)
    data=(TRIAL/'candidate'/VFS).read_bytes()
    require(digest(data)==o['vfs'][VFS],'trial VFS')
    files['payload/'+VFS]=data
    orig[VFS]['sha']=o['vfs'][VFS]
    flag=(TRIAL/'mode-fast').read_bytes()
    require(FLAG not in orig and all((TRIAL/'held'/(tag+'-'+FLAG)).read_bytes()==flag
        for tag in ('B3','B6','B9')),'enabled marker')
    orig[FLAG]=dict(layer=orig['SkyrimStartupStorage.fast']['layer'],sha=digest(flag))
    files['payload/'+FLAG]=flag
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupBranches.audit'})
    require(len(orig)==39 and set(orig).isdisjoint(meta['blocked']) and
            all(digest(files['payload/'+k])==v['sha'] for k,v in orig.items()),'payload')
    with ZipFile(BytesIO(files['StartupCatalog.zip'])) as z:
        content={n:z.read(n) for n in z.namelist()}
    from startup.meta.build_paired import paired_data,require_matching_vfs
    from startup.walkcache.build_addon import package_inputs
    refreshed=paired_data(package_inputs(TRIAL),(ROOT/'.local/Inventory63.exe').read_bytes())
    require(set(content)==set(refreshed)|{'README.md'} and all(content[k]==v for k,v in refreshed.items()
            if k not in {'README.md','catalog.py','catalog.json'}),'companion dependencies')
    # Keep the versioned instructions. The catalog and its installer are regenerated as a pair.
    text=content['README.md'].decode('utf8')
    content=refreshed
    require_matching_vfs(data,content)
    require('85차' in text and 'Startup Catalog 85' in text,'companion version')
    content['README.md']=text.replace('85차','89차').replace('Startup Catalog 85','Startup Catalog 89').encode('utf8')
    files['StartupCatalog.zip']=compiled.unified.zipdata(content)
    with ZipFile(BytesIO(files['StartupCatalog.zip'])) as z:
        require(z.testzip() is None and {n:z.read(n) for n in z.namelist()}==content,'companion archive')
    return meta,files


def guide(raw):
    s=compiled.guide(raw).decode('utf8')
    runs=tested()['runs']
    a,b=([r['seconds']['mo_to_ready'] for r in runs[2:] if r['branch']['fast']==k] for k in (0,1))
    first=s.index('**85차 개인용 시험판**')
    last=s.index('**69차와 이전 시험판',first)
    intro=(
        '**89차 개인 시험판**은 활성 모드 4,404개와 데이터 플러그인 4,262개를 유지했다. '
        'MO2와 게임을 모두 종료하고 같은 SKSE 바로가기로 실행했다. MO2 프로세스 생성부터 로딩 화면 종료와 '
        '메뉴 첫 입력 폴링 준비 중 늦은 시각까지 측정했다. Windows 파일 캐시는 유지했다. '
        f'동일한 빌드에서 폴더 검사를 끈 3회 평균은 {mean(a):.3f}초, 켠 3회 평균은 {mean(b):.3f}초였다. '
        f'첫 대조와 목록 생성 {runs[0]["seconds"]["mo_to_ready"]:.3f}초, '
        f'두 번째 생성 {runs[1]["seconds"]["mo_to_ready"]:.3f}초를 제외했다. '
        '10초대에는 이르지 못했다. 재부팅 직후와 다른 모드팩의 효과는 미검증이다.\n\n'
        '85차 구성에서 64비트 USVFS와 시험용 표시 파일을 바꿨다. '
        '추가 기능의 검사값을 고친 ZIP이다. 끝자리가 79149C8553인 파일은 사용하지 않는다. '
        '90차 별도 진단 한 번에서는 Forms 가속이 켜지지 않아 원래 조회로 진행했고 약 8초가 더 걸렸다. '
        '게임이 실제 메인 메뉴에 도달할 때까지만 동작한다. 먼저 MO2의 현재 매핑을 확인한다. '
        '고정 NTFS 드라이브에서 게임 폴더나 Data의 하위 폴더가 물리적으로 존재하지 않으면 '
        '그 아래 파일의 속성 조회를 줄인다. 변경이 감지되면 폐기하고, 지원 조건이 맞지 않거나 '
        '표본 대조에 실패하면 원래 조회로 돌아간다. '
        '작업 중 파일을 수동으로 바꾸는 경우나 모든 파일 시스템 필터와의 호환성은 확인하지 않았다.\n\n')
    s=(s[:first]+intro+s[last:]).replace('85차 본체의 38개','89차 본체의 39개').replace('파일 34개','파일 35개')
    s=s.replace('SKSE 파일 10개만','SKSE 파일 11개만')
    require('SKSE 파일 11개만' in s and '89차 본체의 39개' in s and '파일 35개' in s and 'StartupCatalog.zip' in s,'guide')
    return s.encode('utf8')
