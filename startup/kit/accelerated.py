"""Optional kit composed exclusively from the final integrated trial's payloads."""
from pathlib import Path
from statistics import mean
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from startup.kit.manage import sha,digest,json_load,require,VFS


def source():
    trial=ROOT/'.local/integratedTrial'
    result=json_load(ROOT/'verification/integrated/comparison.json')
    old=json_load(trial/'before.json')
    require(result['restoration']['restored']['lease_released'],'running trial')
    require(result['plugins']==old['plugins'],'different SKSE modules')
    require(result['vfs']=={k:v['sha'] for k,v in old['B'].items()},'different VFS')
    rows=result['runs']
    require([r['catalog']['mode'] for r in rows]==[1,0,2,2,0,0,2],'unbalanced')
    require(all(r['ahead']['mode']==r['catalog']['mode'] and r['wait']['fast'] for r in rows),'switches')
    for r in rows:
        if not r['catalog']['mode']:continue
        a=r['ahead']
        c=r['catalog']
        require(c['totals']['checked'] and not c['totals']['different'],'directory audit')
        require(not (a['flags'] or a['first'] or a['second'] or a['different']) and a['checks'],'animation audit')
        if a['mode']==2:require(a['used'] and c['totals']['used'],'no reuse')
    require(rows[-1]['navigation']['indices']==[0,1,0] and 'save' in rows[-1],'no game verification')
    require(all(r['seconds']['mo_to_ready']>0 for r in rows),'no timer')
    require(result['warm']['accel']['mo_to_ready']<result['warm']['audit']['mo_to_ready'],'no observed improvement')
    return trial,result,old


def supplement(meta,files):
    t,v,o=source()
    require(meta['prior']=={k:f['sha'] for k,f in o['A'].items()},'reference MO2 drift')
    require(meta['runtime']==o['control']['SkyrimSE.exe'] and meta['mo2']==o['control']['ModOrganizer.exe'],'version')
    expected=meta['payload']
    replacement={'OpenAnimationReplacer.dll','usvfs_x64.dll'}
    new={'SkyrimStartupBulk.dll','SkyrimStartupBulk.fast','OARStartup.fastAhead'}
    merged={**v['vfs'],**v['plugins']}
    require(len(merged)==26,'unrecognized trial')
    for k in ('OARStartup.fastAhead','SkyrimStartupBulk.fast'):
        archived=[t/'held'/(tag+'-'+k) for tag in ('B5','B8')]
        require(all(sha(path)==sha(t/'mode-fast') for path in archived),'missing switch')
        merged[k]=sha(t/'mode-fast')
    merged['SkyrimStartupPixels.fast']=sha(t/'mode-fast')
    require(set(merged)==set(expected)|new,'unexpected result')
    for k,h in merged.items():
        if k not in replacement|new:
            require(expected[k]['sha']==h and digest(files['payload/'+k])==h,'different shared layer '+k)
            continue
        p=t/'candidate'/k
        if k in ('OARStartup.fastAhead','SkyrimStartupBulk.fast'):p=t/'mode-fast'
        require(sha(p)==h,'changed tested file '+k)
        layer='vfs' if k in VFS else 'core' if k.startswith('SkyrimStartupBulk.') else 'tested'
        expected[k]=dict(sha=h,layer=layer)
        files['payload/'+k]=p.read_bytes()
    meta['blocked']=sorted((set(meta['blocked'])-new)|{'OARStartup.auditAhead','SkyrimStartupBulk.audit'})
    require(set(meta['blocked']).isdisjoint(expected),'unusable source')
    return meta,files


def guide(raw):
    _,result,_=source()
    s=raw.decode('utf8')
    start=s.index('MO2와 게임을 모두 닫고')
    end=s.index('Steam Skyrim',start)
    a,b=(result['warm'][key]['mo_to_ready'] for key in ('audit','accel'))
    rows=result['runs'][1:]
    fast=[r['seconds']['mo_to_ready'] for r in rows if r['catalog']['fast']]
    require(abs(mean(fast)-b)<0.0001,'time verification')
    intro=(f'같은 통합판에서 폴더 조회와 OAR 사전 읽기를 함께 켜고 끄며 비교했다. 두 기능을 끈 세 번은 메뉴 조작 준비까지 평균 {a:.3f}초, '
           f'두 기능을 켠 세 번은 평균 {b:.3f}초였다. 가장 빠른 실행은 {min(fast):.3f}초였다. '
           'MO2와 게임을 모두 닫고 시작했고 Windows 파일 캐시는 비우지 않았다. 10초대 목표에는 미달했다.\n\n'
           '시작 중 실제 디렉터리 정보를 미리 읽고 OAR가 등록할 애니메이션 목록과 해시를 준비한다. '
           '변경 감시나 대조에 실패하면 해당 작업은 일반 조회에 맡긴다. 모드를 실행 중에 갱신하거나 '
           '외부 하드링크를 통해 파일을 바꾸는 환경은 확인하지 못했다. 기존 개인 시험판을 적용했다면 '
           '먼저 그때 압축으로 복원한 뒤 이 도구를 쓴다.\n\n')
    s=s[:start]+intro+s[end:]
    s=s.replace('36차에 쓴 24개','49차 가속 실행에 쓴 29개').replace('SKSE 파일 20개','SKSE 파일 25개')
    s=s.replace('check --root "D:\\MO2" --photos','check --root "D:\\MO2" --photos --wait')
    a=s.index('기본 tested는')
    b=s.index('## 구성 및 출처',a)
    s=s[:a]+('검사.cmd와 적용.cmd는 tested에 --wait와 --photos를 더한다. 40차의 메인 스레드 대기 변경은 '
               '--wait를 빼면 제외된다. core는 MO2 공용 파일 4개와 SKSE 파일 9개만 사용하며 애니메이션 모듈을 교체하지 않는다. '
               'vfs는 MO2 공용 파일 4개만 선택한다. 이 구성에서는 사전 읽기를 시작하는 SKSE 모듈도 제외된다. '
               '이번 측정값은 전체 조합에서 얻었다.\n\n')+s[b:]
    require('파일 25개' in s and '29개' in s,'guide drift')
    return s.encode('utf8')
