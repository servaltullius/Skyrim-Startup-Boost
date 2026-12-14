"""Verify the two optional clients and, if justified, the combined MO2 changes."""
from pathlib import Path
from statistics import mean
from zipfile import ZipFile
from io import BytesIO

from startup.kit import combined
from startup.kit.manage import sha,digest,json_load,require
from startup.walkcache.build_addon import archive as zipdata,package_inputs,script_settings
from startup.meta.render import render

ROOT=Path(__file__).resolve().parents[2]
VER=ROOT/'verification/unified'
TRIAL=ROOT/'.local/verifiedStartupTrial'
STAMP='SkyrimStartupStorage.fast'
FIXED={'SkyrimStartupForms.dll':'38BF82DC7146B9B81CCB7B3CE4955716BB7D4D14992867F3FE1BD1FAAFDD995F',
       'SkyrimStartupPixels.dll':'DB40346E67227EF39DE0178661F91E9B21F99D00801C40C06C035CC415E65034'}


def replication():
    from startup.combo.replication import compare
    first=json_load(VER/'comparison.json')
    second=json_load(VER.parent/'unifiedRepeat/comparison.json')
    result=compare(first,second)
    require(result==json_load(VER/'replication.json'),'combined comparison changed')
    for key in ('mo_to_ready','mo_to_game'):
        for group in ('repeat_only','all_pairs','without_first_pair'):
            data=result['phases'][key][group]
            require(data['mean_change']<0 and 2*data['wins']>len(data['pairs']),
                    'insufficient replication '+key+' '+group)
    return result


def archive():
    report=json_load(VER/'comparison.json')
    source=json_load(TRIAL/'before.json')
    require(report['restoration']['restored']['lease_released'] and
            report['plugins']==source['plugins'] and
            report['vfs']=={k:v['sha'] for k,v in source['B'].items()},'trial provenance')
    require(all(report['plugins'][k]==v for k,v in FIXED.items()),'incorrect optional clients')
    runs=report['runs']
    require([r['unified']['fast'] for r in runs]==[0,0,0,1,1,0,0,1] and
            [r['mapper']['mode'] for r in runs]==['CACHE']*2+['LOAD']*6,'launch order')
    for i,r in enumerate(runs):
        f=r['unified']['fast']
        require(r['early']['fast']==r['patterns']['fast']==r['training']['fast']==int(i>0)
                and r['early']['before']==r['early']['restored']
                and r['patterns']['raw']['mismatch']==r['storage']['different']==r['training']['metrics']['different']==0
                and r['metadata']['fast']==int(not i or f) and r['storage']['fast']==f,'mixed trial')
        if not i or f:
            require(r['metadata']['complete'] and r['metadata']['lookups']==report['meta']['source']['files'],
                    'incomplete ahead reads')
        if f:
            require(r['storage']['stored']>0 and r['training']['metrics']['used']==runs[0]['training']['metrics']['checked'],
                    'no use')
    require(runs[-1]['navigation']['indices']==[0,1,0] and runs[-1]['save']['frames']>200,'menu or save')
    a,b=([r['seconds']['mo_to_ready'] for r in runs[2:] if r['unified']['fast']==v] for v in (0,1))
    return report,source,a,b


def supplement(meta,files):
    from startup.meta.build_paired import paired_data
    meta,files=combined.supplement(meta,files)
    report,old,base,fast=archive()
    replication()
    require(mean(fast)<mean(base) and sum(y<x for x,y in zip(base,fast))>=2,'timing not confirmed')
    require(meta['prior']=={k:v['sha'] for k,v in old['A'].items()}
            and meta['runtime']==old['control']['SkyrimSE.exe'] and meta['mo2']==old['control']['ModOrganizer.exe'],
            'unverified local kit')
    expected=meta['payload']
    seen={**report['vfs'],**report['plugins']}
    flag=TRIAL/'mode-fast'
    for name in ['OARStartup.fastAhead','SkyrimStartupBulk.fast','SkyrimStartupPlacement.fast',
                 'ActiveStartup.fast','SkyrimStartupPatterns.fast','SkyrimStartupIni.fast',STAMP]:
        for tag in (('B6','B9') if name==STAMP else ('B9',)):
            require(sha(TRIAL/'held'/(tag+'-'+name))==sha(flag),'active marker '+name)
        seen[name]=sha(flag)
    require(sha(TRIAL/'held/mode-9-fast')==sha(flag),'pixel mode')
    seen['SkyrimStartupPixels.fast']=sha(flag)
    revisions={'usvfs_x64.dll',*FIXED}
    require(set(seen)==set(expected)|{STAMP} and
            {name for name,rec in expected.items() if seen[name]!=rec['sha']}==revisions,'unexpected revision')
    for name in revisions|{STAMP}:
        path=flag if name==STAMP else TRIAL/'candidate'/name
        require(sha(path)==seen[name],'trial file changed')
        files['payload/'+name]=path.read_bytes()
        expected[name]=dict(sha=seen[name],layer='core' if name==STAMP else expected[name]['layer'])
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupStorage.audit','SkyrimStartupOutlines.dll',
        'SkyrimStartupComplement.dll','SkyrimStartupRoots.fast','SkyrimStartupRoots.audit',
        'SkyrimStartupRaw.fast','SkyrimStartupRaw.audit'})
    require(set(meta['blocked']).isdisjoint(seen) and len(seen)==37 and
            {k:v['sha'] for k,v in expected.items()}==seen and
            all(digest(files['payload/'+k])==h for k,h in seen.items()),'files')
    inputs=package_inputs(TRIAL)
    test=TRIAL/'metadata'
    require(sha(TRIAL/'held/StartupMetadata.py')==report['meta']['script'].upper() and
            (TRIAL/'held/StartupMetadata.py').read_bytes()==render(Path(script_settings((TRIAL/'held/StartupCatalog.py').read_bytes())['instance']),test,4),'reader source')
    bundle=paired_data(inputs,(ROOT/'.local/Inventory63.exe').read_bytes())
    manual=(ROOT/'startup/walkcache/ADDON.md').read_text('utf8')
    manual=manual.replace('Startup Catalog 63','Startup Catalog 76').replace('60차','76차')
    manual=manual.replace('StartupCatalog.py 한 파일','StartupCatalog.py와 StartupMetadata.py 두 파일')
    manual=manual.replace('설치를 시작할 때 선택돼 있던 프로필에만 임시 설정을 연결하며',
                          '목록의 임시 설정은 설치 당시 선택된 프로필에만 연결하며')
    manual+='\n## 추가로 확인할 점\n\n'
    manual+=('StartupMetadata.py는 같은 MO2 인스턴스의 모든 프로필에서 실행될 수 있다. '
             'MO2가 켜진 동안 초기화 초기에 최대 네 스레드에서 설치된 모드의 meta.ini 정보를 읽는다. '
             '저장한 메타데이터를 다음 실행에서 사용하지 않는다. '
             '최초 실행 알림이나 MO2 종료 시 해제한다. 실행 상태는 metadata/state 아래에 기록된다. '
             '같은 PID의 기록이 있거나 준비 조건이 맞지 않으면 자동으로 건너뛴다. '
             '두 플러그인은 함께 적용하고 같은 추가 기능 복원 도구로 회수한다.\n')
    bundle['README.md']=manual.encode('utf8')
    files['StartupCatalog.zip']=zipdata(bundle)
    with ZipFile(BytesIO(files['StartupCatalog.zip'])) as z:
        require(z.testzip() is None and all(z.read(k)==v for k,v in bundle.items()),'add-on')
    return meta,files


def guide(raw):
    s=combined.guide(raw).decode('utf8')
    archive()
    start=s.index('같은 프로필에서 60차 기능만 켠')
    end=s.index('**측정한 구성에는',start)
    result=replication()
    ready=result['phases']['mo_to_ready']
    pooled=ready['all_pairs']
    repeated=ready['repeat_only']
    clean=ready['without_first_pair']
    initial=[value for pair in result['preparation'] for value in pair]
    launcher=result['phases']['mo_to_game']['all_pairs']
    summary=(f'활성 모드 4,404개와 활성 플러그인 4,262개를 유지한 한 프로필에서 '
             f'기존 기능만 켠 여섯 번은 평균 {pooled["base_mean"]:.3f}초, 두 기능을 추가한 여섯 번은 평균 {pooled["unified_mean"]:.3f}초였다. '
             f'여섯 쌍 중 {pooled["wins"]}쌍에서 짧아졌고 추가 기능을 켠 최단 기록은 {min(pooled["unified"]):.3f}초였다. '
             f'MO2에서 게임 생성까지 평균 {-launcher["mean_change"]:.3f}초 줄었다. '
             f'첫 검증과 목록을 준비한 네 번은 {min(initial):.3f}~{max(initial):.3f}초였으며 반복 평균에서 분리했다. '
             '매번 MO2와 게임이 종료된 상태에서 MO2 생성부터 로딩 화면 종료와 첫 입력 준비까지 측정했다. '
             'Windows 파일 캐시는 유지했다. 첫 대조 실행 중 별도 설치 도구 시험이 약 2.5초 겹쳤다. '
             f'이 쌍 전체를 빼면 평균 {-clean["mean_change"]:.3f}초, 독립적으로 다시 측정한 세 쌍은 평균 {-repeated["mean_change"]:.3f}초 줄었다. '
             '10초대 목표에는 도달하지 못했다.\n\n'
             '76차에는 MO2의 meta.ini 병렬 읽기와 가상 파일 시스템의 경로 변환용 메모리 재사용을 추가했다. '
             '경로 검색 결과를 저장하지 않는다. 추가 기능에서 메타데이터 읽기는 같은 인스턴스의 모든 프로필에 영향을 줄 수 있다. '
             '게임을 미리 실행하거나 종료 후 대기시키지 않는다.\n\n'
             '**수정한 오류**는 69차에도 들어 있는 기존 SkyrimStartupForms에서 초기화 중 메모리 확보에 실패하면 게임이 종료되던 문제다. '
             'Forms와 Pixels 0.1.1은 사용할 수 없는 경우 해당 가속을 포기한다. '
             '문서의 SKSE 폴더에 있는 SkyrimStartupForms.log와 SkyrimStartupPixels.log에 idle이 기록되면 '
             '그 기능이 꺼진 것이므로 여기서 측정한 구성과 다르다.\n\n')
    s=s[:start]+summary+s[end:]
    s=s.replace('69차 본체의 36개','76차 본체의 37개').replace('SKSE 파일 32개','SKSE 파일 33개')
    s=s.replace('추가 기능 안내의 60차 본체는 이 69차 한 개로 대체한다. ','')
    s=s.replace('추가 기능은 선택한 프로필에만 적용되며','자동 목록은 선택한 프로필에만 적용되며')
    require('파일 33개' in s and '37개' in s and 'StartupCatalog.zip' in s and '69차 본체의' not in s,'guide totals')
    return s.encode('utf8')
