"""Pin the startup-only affinity variant to the fully restored live trial."""
from pathlib import Path
from statistics import mean
from startup.kit.manage import sha,digest,json_load,require
from startup.kit import accelerated

ROOT=Path(__file__).resolve().parents[2]


def archive():
    path=ROOT/'.local/placementTrial'
    result=json_load(ROOT/'verification/placement/comparison.json')
    original=json_load(path/'before.json')
    runs=result['runs']
    require(result['restoration']['restored']['lease_released'],'trial not released')
    require(original['plugins']==result['plugins'] and
            result['vfs']=={k:v['sha'] for k,v in original['B'].items()},'file drift')
    require([r['placement']['fast'] for r in runs]==[0,0,1,1,0,0,1],'trial modes')
    require([r['catalog']['mode'] for r in runs]==[1,2,2,2,2,2,2],'catalog mode')
    for r in runs:
        p=r['placement']['main']
        w=r['placement']['worker']
        require(p['restored']==p['before'] and not (p['err'] or p['workererr'] or w['error'])
                and w['done'] and w['before']==w['after'],'thread state')
        if r['placement']['fast']:
            require(p['during']==p['chosen'] and p['loadermask']==p['workertarget'],'selection')
        require(r['wait']['fast'] and r['catalog']['totals']['checked'] and not r['catalog']['totals']['different']
                and r['ahead']['checks'] and not r['ahead']['different'],'shared feature validation')
    require(runs[-1]['navigation']['indices']==[0,1,0] and runs[-1]['save']['frames']>200,'game test')
    controls,fast=([r['seconds']['mo_to_ready'] for r in runs[1:] if r['placement']['fast']==flag]
                   for flag in (0,1))
    require(0<mean(fast)<mean(controls) and sum(b<a for a,b in zip(controls,fast))>=2,'unclear speed gain')
    return path,result,original,controls,fast


def supplement(meta,files):
    meta,files=accelerated.supplement(meta,files)
    t,r,o,_,_=archive()
    require(meta['prior']=={k:v['sha'] for k,v in o['A'].items()} and
            meta['runtime']==o['control']['SkyrimSE.exe'] and meta['mo2']==o['control']['ModOrganizer.exe'],
            'wrong baseline')
    tested={**r['vfs'],**r['plugins']}
    marker=sha(t/'mode-fast')
    for k,labels in [('OARStartup.fastAhead',['B8']),('SkyrimStartupBulk.fast',['B8']),
                     ('SkyrimStartupPlacement.fast',['B5','B8'])]:
        require(all(sha(t/'held'/(label+'-'+k))==marker for label in labels),'missing switch')
        tested[k]=marker
    tested['SkyrimStartupPixels.fast']=marker
    for k,file in [('SkyrimStartupPlacement.dll',t/'held/SkyrimStartupPlacement.dll'),
                   ('SkyrimStartupPlacement.fast',t/'mode-fast')]:
        require(k not in meta['payload'] and sha(file)==tested[k],'wrong trial file')
        meta['payload'][k]=dict(sha=tested[k],layer='tested')
        files['payload/'+k]=file.read_bytes()
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupSchedule.dll','SkyrimStartupSchedule.fast'})
    require(set(meta['blocked']).isdisjoint(tested) and len(tested)==31,'overlap')
    require({k:v['sha'] for k,v in meta['payload'].items()}==tested,'incomplete payload')
    require(all(digest(files['payload/'+k])==h for k,h in tested.items()),'byte drift')
    return meta,files


def guide(raw):
    s=accelerated.guide(raw).decode('utf8')
    _,_,_,controls,fast=archive()
    count=sum(b<a for a,b in zip(controls,fast))
    start=s.index('같은 통합판에서')
    end=s.index('시작 중 실제 디렉터리',start)
    summary=(f'60차 실게임 시험에서 49차 조합에 시작 스레드의 코어 배정을 추가했다. '
             f'조작 준비까지 대조 세 번은 평균 {mean(controls):.3f}초, 변경 세 번은 평균 {mean(fast):.3f}초였다. '
             f'가장 빠른 실행은 {min(fast):.3f}초였고 세 쌍 중 {count}쌍에서 빨라졌다. '
             'MO2와 게임을 매번 닫고 실행했다. 운영체제 파일 캐시는 비우지 않았다. 10초대 목표에는 미달했다.\n\n'
             '게임 초기화 중 여유가 있는 논리 프로세서를 선택해 메인 스레드와 데이터 로더에 각각 한 개씩 배정한다. '
             '메인 스레드는 입력 초기화 시 원래 설정으로 돌리고 로더는 메뉴 전에 종료된다. '
             '서로 다른 CPU 구조, 전력 설정과 백그라운드 작업에 따라 이득이 달라지거나 느려질 수도 있다. '
             '초기 CPU 배정을 원치 않으면 49차 압축을 별도로 사용한다. 두 패키지를 겹쳐 설치하지 않는다.\n\n')
    s=s[:start]+summary+s[end:]
    s=s.replace('49차 가속 실행에 쓴 29개','60차 가속 실행에 쓴 31개').replace('SKSE 파일 25개','SKSE 파일 27개')
    require('파일 27개' in s and '31개' in s,'guide totals')
    return s.encode('utf8')
