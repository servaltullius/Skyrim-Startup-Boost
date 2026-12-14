"""Add the tested form table only in the full personal profile. No update to an installed DLL."""
from pathlib import Path
from zipfile import ZipFile
from startup.kit import branches
from startup.kit.manage import require,digest,sha,json_load
from startup.formpages.direct import ORIGINAL,PIN
from startup.formpages.verify import ORDER,stats

ROOT=Path(__file__).resolve().parents[2]
VER=ROOT/'verification/formPages'
TRIAL=ROOT/'.local/formPageTrial'
DIRECT=ROOT/'.local/referencePagesTrial'
FLAG='SkyrimStartupFormPages.fast'
DLL='EngineFixes.dll'


def tested():
    pages=json_load(VER/'comparison.json')
    full=json_load(ROOT/'verification/referencePages/comparison.json')
    for doc in (pages,full):
        r=doc['restoration']['restored']
        require(r['lease_released'] and r['rootbuilder'] and not r['running'] and
                r['controls_verified']==26,'not restored')
        require(all(r['control'][k]==v for k,v in ORIGINAL.items()),'originals changed')
    runs=pages['runs']
    require(pages['plugins']==full['plugins'] and pages['vfs']==full['vfs'] and
            full['package']['separate_trial_module']=={DLL:PIN} and full['package']['addon_verified'] and
            full['plugins'][DLL]==PIN,'different tested build')
    require([r['pages']['data']['mode'] for r in runs]==list(ORDER),'unverified order')
    for stage in ('data','save'):
        r=runs[0]['pages'][stage]
        require(r['mode']==1 and not r['different'] and not r['spilled'] and
                r['compared']==sum(r[k] for k in ('reads','updates','primes','erases'))>0,'audit coverage')
    direct=full['runs']
    require([r['label'] for r in direct]==['A1',*[f'B{i}' for i in range(1,8)],'A2'],'reference order')
    for r in direct[1:-1]:
        a=r['pages']['data']
        require(a['mode']==2 and a['hits']>0 and a['spilled']==a['different']==0,'active table')
    require(all(r['pages']=={'original':True} for r in (direct[0],direct[-1])),'original table')
    for r in (runs[-1],direct[5]):
        require(r['navigation']['indices']==[0,1,0] and r['save']['frames']>200 and
                r['pages']['save']['mode']==2 and not r['pages']['save']['spilled'],'interaction')
    effects=stats(runs[2:])
    require(effects==json_load(VER/'effect.json') and all(
        max(effects[k]['pairs'])<0 for k in ('input_to_data','mo_to_ready')),'missing paired gains')
    return pages,full


def supplement(meta,files):
    meta,files=branches.supplement(meta,files)
    pages,full=tested()
    entries=meta['payload']
    expected={**pages['plugins'],**pages['vfs']}
    require(len(entries)==39 and DLL not in entries and FLAG not in entries and
            all(entries[k]['sha']==h for k,h in expected.items() if k!=DLL),'prior clients')
    source=ROOT/'.local/efPaged95'/DLL
    data=source.read_bytes()
    require(digest(data)==PIN,'trial DLL')
    flag=(TRIAL/'mode-fast').read_bytes()
    for folder,tags in ((TRIAL,('B3','B6','B9')),(DIRECT,('B9',))):
        require(all((folder/'held'/(name+'-'+FLAG)).read_bytes()==flag for name in tags),'selection')
    require(not set(ORIGINAL)&(set(meta['dependencies'])|set(meta['blocked'])|set(meta['required'])),
            'duplicate dependency')
    meta['dependencies'].update(ORIGINAL)
    for key,body in ((DLL,data),(FLAG,flag)):
        entries[key]=dict(layer='tested',sha=digest(body))
        files['payload/'+key]=body
    meta['blocked']=sorted(set(meta['blocked'])|{'SkyrimStartupFormPages.audit','SkyrimStartupContext.fast'})
    require(len(entries)==41 and set(entries).isdisjoint(meta['blocked']) and
            all(digest(files['payload/'+k])==v['sha'] for k,v in entries.items()),'payload')
    orig=ROOT/'.local/engineForms95'
    prefix='licenses/EngineFixes/'
    files[prefix+'LICENSE']=(orig/'LICENSE').read_bytes()
    files[prefix+'CommonLibSSE-LICENSE']=(orig/'extern/CommonLibSSE/LICENSE').read_bytes()
    notices=ROOT/'.local/efBuild95/vcpkg_installed/x64-windows-static/share'
    for f in notices.glob('*/copyright'):
        files[prefix+f.parent.name+'/copyright']=f.read_bytes()
    for name in ('tbb','safetyhook','spdlog','xbyak','toml11','zydis','fmt','simpleini','rsm-binary-io'):
        require(prefix+name+'/copyright' in files,'dependency notice '+name)
    for name in ('Index.h','Original.h','Plugin.h','prepare.py'):
        files['source/EngineFixes/'+name]=(ROOT/'startup/formpages'/name).read_bytes()
    files['source/EngineFixes/UPSTREAM.txt']=(
        'Engine Fixes 7.0.20 + local form index experiment\r\n'
        'https://github.com/aers/EngineFixesSkyrim64/tree/af982b0b57d8d8935686faaf1f8c49508baf0bd1\r\n'
        'CommonLibSSE 1533381f7e431c2d1c37ace868ffd9442ccbb2c3\r\n'
        'The local form index sources are for reference in the original benchmark project.\r\n'
        'This DLL is not a release from aers. No compiled game data or saves are included.\r\n').encode()
    # Preserve the verified companion from the 89 revision, including its own documentation.
    archive=full['package']
    base=ROOT/'dist'/archive['archive']
    require(sha(base)==archive['sha256'],'base archive')
    with ZipFile(base) as z:
        require(z.read('StartupCatalog.zip')==files['StartupCatalog.zip'] and
                all(z.read(k)==files[k] for k in z.namelist() if k.startswith('payload/')),'base files')
    return meta,files


def guide(raw):
    s=branches.guide(raw).decode('utf8')
    pages,full=tested()
    effects=stats(pages['runs'][2:])['mo_to_ready']
    a=full['groups']['stock']['mo_to_ready']['mean']
    b=full['groups']['warm']['mo_to_ready']['mean']
    pos=s.index('**89차 개인 시험판**')
    end=s.index('**69차와 이전 시험판',pos)
    message=(
        '**97차 개인용 시험판**은 Steam 1.6.1170과 이 PC의 MO2 구성을 기준으로 검증했다. '
        '원래 모드팩에는 이미 Faster USVFS와 로딩 단축 모드가 있었다. 매번 MO2와 게임을 종료하고 '
        '활성 모드 4,404개와 데이터 플러그인 4,262개를 유지했다. Windows 파일 캐시는 유지했다. '
        f'기존 두 번 평균 {a:.3f}초, 이 조합 첫 실행 {full["runs"][1]["seconds"]["mo_to_ready"]:.3f}초, '
        f'두 번째 {full["runs"][2]["seconds"]["mo_to_ready"]:.3f}초, 일반 세 번 평균 {b:.3f}초였다. '
        '시작은 MO2 생성, 끝은 로딩 메뉴 종료와 SPS 입력 폴링 중 늦은 시각이다. '
        '10초대에는 이르지 못했다. 재부팅 직후와 다른 모드팩, 장시간 플레이는 미검증이다.\n\n'
        '**이 버전은 Engine Fixes 7.0.20에 변경을 적용한 개인 실험본을 포함한다.** '
        '원래 모드의 공인 배포판이 아니다. tested 구성에서만 원래 DLL보다 우선하는 사본과 표시 파일을 '
        'overwrite에 추가한다. 원래 모드와 설정은 유지해야 하며 별도 모드로 중복 설치하지 않는다. '
        '원본 DLL, 설정, 사전 로드 파일이 시험한 것과 다르면 중단한다. 폼 ID 표는 게임이 끝날 때까지 동작한다. '
        '가변 부분 상한은 192MiB이고 설치한 PC의 전체 메모리 사용량 차이는 재지 않았다. '
        '할당에 실패한 범위는 기존 표로 처리한다. '
        f'95차에서 동일 DLL로 기존 표와 새 표를 바꿨을 때 평균 {effects["baseline_mean"]:.3f}초와 '
        f'{effects["optimized_mean"]:.3f}초였다. 위 97차의 차이에 더하지 않는다.\n\n'
        '89차 수정본의 64비트 USVFS와 동봉된 목록 기능을 그대로 사용한다. '
        '89차 초안 중 끝자리가 79149C8553인 파일은 사용하지 않는다. 이전 시험판의 추가 기능과 본체는 '
        '해당 버전으로 먼저 복원해야 한다. 90차 별도 진단에서는 원래 조회로 복귀한 경우에 약 8초가 더 걸렸다. '
        '가상 경로 확인, 폴더 변경 감지, 표본 검사 등 기존 조건을 유지한다. 실행 중 모드 파일을 동시에 '
        '바꾸는 경우나 모든 파일 시스템 필터와의 호환성은 검증하지 않았다.\n\n')
    s=(s[:pos]+message+s[end:]).replace('89차 본체의 39개','97차 본체의 41개').replace('파일 35개','파일 37개')
    require('SKSE 파일 11개만' in s and '97차 본체의 41개' in s and '파일 37개' in s and
            'StartupCatalog.zip' in s,'guide')
    return s.encode('utf8')
