"""Render only the closed-start comparison. Forum body has no script, form or external URL."""
from html import escape
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.reference.verify_direct import compare,validate_times,WARM,PROFILED

REPORT=ROOT/'verification/referenceLatest/comparison.json'
COMPILED=ROOT/'verification/referenceCompiled/comparison.json'
BRANCHES=ROOT/'verification/referenceBranches/comparison.json'
PAGES=ROOT/'verification/referencePages/comparison.json'
VERSIONS={37:'78',38:'86',39:'90'}
PHASES=[('mo_to_game','MO2 → 게임 생성'),('game_to_input','게임 → 입력 초기화'),
        ('input_to_data','입력 초기화 → 데이터'),('data_to_menu','데이터 → 메뉴 열림')]


def safe(record):
    rows=record['runs']
    validate_times(rows)
    groups,delta=compare(rows)
    if groups!=record['groups'] or delta!=record['reduction']:raise ValueError('report changed')
    if record['profiled']!=PROFILED or record['ordinary']!=WARM:raise ValueError('labels changed')
    if not (record['restoration']['restored']['lease_released'] and record['package']['addon_verified']):
        raise ValueError('unverified')
    selected={r['label']:r for r in rows}
    for tag,r in selected.items():
        if r.get('profiled',False)!=(tag in PROFILED):raise ValueError('profiled sample')
        if tag.startswith('B'):
            if r['mapper']['mode']!=('CACHE' if tag in ('B1','B2') else 'LOAD'):
                raise ValueError('cache status')
            if not r['unified']['fast'] or not r['metadata']['complete']:raise ValueError('inactive optimization')
    checked=selected['B5']
    if not (checked['navigation']['indices']==[0,1,0] and checked['save']['hud'] and
            checked['save']['player'] and checked['save']['frames']>200):
        raise ValueError('menu or save')
    return groups,delta,selected


def bar(label,seconds,color,maximum):
    return (f'<p style="margin:17px 0 6px;color:#f1f5f8;font-size:14px;line-height:1.6">'
            f'{escape(label)}　<strong style="color:{color}">{seconds:.2f}초</strong></p>'
            '<div style="background:#364652;border-radius:3px;height:12px">'
            f'<div style="border-radius:3px;height:12px;background:{color};width:{100*seconds/maximum:.3f}%"></div></div>')


def branch_note(rows):
    samples=[]
    for tag in ['B1','B2',*WARM,*PROFILED]:
        v=rows[tag]['branch']
        if (v['mode']!=2 or v['armed']!=1 or v['fast']!=1 or v['used']<=0 or v['checked']<=0 or
            v['failed'] or v['different'] or v['pending'] or v['game']+v['data']!=v['used']+v['checked']):
            raise ValueError('unverified path reuse')
        if tag in WARM:samples.append(v['used'])
    return ('<p>이번엔 MO2가 지금 어떤 파일을 연결하는지 먼저 확인한 뒤, 실제 디스크에 상위 폴더가 없는 경로를 '
            '윈도우에 반복해서 물어보는 횟수도 줄였음. 폴더가 바뀌면 다시 확인하고, 일부 요청은 실제 응답과 대조함. '
            f'이렇게 생략한 속성 조회가 반복 실행 한 번에 {min(samples):,}~{max(samples):,}건이었음. '
            '앞의 전체 단축 시간은 지금까지 손본 걸 다 합쳐서 측정한 값임.</p>\n')


def diagnostic_note(rows):
    notes=[]
    for tag in ['B1','B2',*WARM,*PROFILED]:
        row=rows[tag]
        route=row['links']['SkyrimStartupForms']
        issue=row.get('diagnostic_fallback')
        if issue:
            if (issue!='SkyrimStartupForms' or tag not in PROFILED or
                route.get('active') is not False or route.get('reason')!='no_compatible_storage'
                or row['resolver']!={'mode':'off'}):
                raise ValueError('unexpected fallback')
            elapsed=row['seconds']['mo_to_ready']
            notes.append(f'별도 CPU 진단 중 한 번은 실행에 필요한 공간을 얻지 못해 '
                         f'폼 조회 가속이 풀렸고, 메뉴 조작 준비까지 {elapsed:.2f}초 걸렸음. '
                         '원래 조회로 돌아가서 메뉴까지 진행했음. 일반 실행 세 번에선 가속이 모두 켜졌음.')
        elif (row['resolver'].get('fast',0)<=0 or 'local' not in route or
              route['bytes']!=(0 if route['local'] else 14)):
            raise ValueError('missing resolver')
    if len(notes)>1:raise ValueError('unexpected diagnostic set')
    return '<p>'+notes[0]+'</p>\n' if notes else ''


def counts_text(rows):
    def counts(keys):
        values=[rows[tag]['kid']['order']['totals']['HighHeel'].split('/')[0] for tag in keys]
        if not all(v.isdecimal() for v in values):raise ValueError('count')
        return ' / '.join(values)
    return (f"HighHeel 키워드 배포 집계는 기존 두 번에 {counts(['A1','A2'])}건, "
            f"시험판 반복 세 번에 {counts(WARM)}건이었음. 이전 측정에선 기존 설정에서도 집계가 달라졌음.")


def pages_note(doc,rows):
    from startup.formpages.verify import PIN,stats as page_stats,ORDER
    if (doc['package'].get('separate_trial_module')!={'EngineFixes.dll':PIN} or
        doc['plugins'].get('EngineFixes.dll')!=PIN):raise ValueError('form table build')
    saved=json.loads((ROOT/'verification/formPages/comparison.json').read_text('utf8'))
    if saved['plugins']!=doc['plugins'] or saved['vfs']!=doc['vfs']:raise ValueError('different clients')
    if not saved['restoration']['restored']['lease_released']:raise ValueError('audit not restored')
    comparison=saved['runs']
    audit=comparison[0]['pages']
    if [r['pages']['data']['mode'] for r in comparison]!=list(ORDER):raise ValueError('unconfirmed order')
    for stage in ('data','save'):
        h=audit[stage]
        if h['mode']!=1 or h['different'] or h['spilled'] or h['compared']!=sum(
                h[k] for k in ('reads','updates','erases','primes')) or h['compared']<=0:
            raise ValueError('unconfirmed form table')
    if any(rows[t]['pages']!={'original':True} for t in ('A1','A2')):raise ValueError('wrong original')
    for t in ['B1','B2',*WARM,*PROFILED]:
        h=rows[t]['pages']['data']
        if h['mode']!=2 or h['reads']<=0 or h['spilled'] or h['different']:raise ValueError('form table not active')
    effect=page_stats(comparison[2:])['mo_to_ready']
    if effect['mean_change']>=0:raise ValueError('no gain')
    return (f'<p>이번엔 Engine Fixes의 공개 소스에서 게임 데이터인 폼을 ID로 찾는 표도 바꿨음. '
            'ID 범위 전체를 한 번에 잡지 않고 실제 값이 들어오는 구간만 작은 표로 나눠서 준비함. '
            f'별도 비교 실행에서 테스트 세이브에 들어가기까지 조회·등록·삭제 {audit["save"]["compared"]:,}건을 '
            '기존 표와 대조했고 결과가 다른 건 없었음.</p>\n'
            f'<p>같은 빌드에서 폼 표만 바꿔 세 쌍을 시험했을 때 평균 {effect["baseline_mean"]:.2f}초에서 '
            f'{effect["optimized_mean"]:.2f}초가 됐음. 이 비교의 가장 빠른 한 번은 {min(effect["optimized"]):.2f}초. '
            '지금 글 위의 평균은 원래 모드팩과 새 조합을 직접 비교해서 따로 낸 값임. '
            '폼을 읽기 전의 초기화 시간도 들쭉날쭉해서 차이 전부가 표 하나 덕분이라고 보기는 어려움.</p>\n')


def render(doc):
    g,delta,rows=safe(doc)
    files=doc['package'].get('files')
    if files not in VERSIONS:raise ValueError('unknown package')
    branches=files==39
    compiled=files in (38,39)
    if compiled:
        folder='physicalBranches' if branches else 'compilerLocal'
        package=json.loads((ROOT/'verification'/folder/'package.json').read_text('utf8'))
        if not all(doc['package'][k]==package[k] for k in ('archive','sha256')):
            raise ValueError('package changed')
        for tag in ['B1','B2',*WARM,*PROFILED]:
            row=rows[tag]
            if not all(row['pool'][s]['mode']==2 and row['pool'][s]['active'] for s in ['data','face']):
                raise ValueError('reuse not active')
        note=('<p>이번엔 공개 소스가 있는 모듈 5개를 실제 실행 기록에 맞춰 다시 컴파일했음. '
              '플러그인 안에서 자주 할당하는 메모리를 두 작업에 한해 재사용하게 했고, '
              '게임 엔진 전체를 다시 컴파일하거나 기존 스크립트를 변환하진 않았음. '
              '실행 기록을 모을 때 한 번은 계측 부하가 너무 커서 내가 띄운 시험 게임만 강제 종료했음. '
              '여기서 비교한 파일에선 그 계측을 뺐음.</p>\n')
    else:note=''
    if branches:note=branch_note(rows)+note+diagnostic_note(rows)
    if 'separate_trial_module' in doc['package']:
        if not branches:raise ValueError('unexpected extra module')
        note=pages_note(doc,rows)+note
    elif any('pages' in row for row in rows.values()):raise ValueError('missing separate module')
    def avg(n,key='mo_to_ready'):
        return g[n][key]['mean']
    def seconds(tags):
        return ' / '.join(f"{rows[tag]['seconds']['mo_to_ready']:.2f}" for tag in tags)
    before,after=avg('stock'),avg('warm')
    start,next_start=avg('first'),avg('second')
    headline=f'모드 4,404개 켠 스카이림, MO2부터 메뉴까지 평균 {before:.1f}초 → {after:.1f}초'
    total=delta['mo_to_ready']
    save=rows['B5']['seconds']['save_pre_to_post']
    frames=rows['B5']['save']['frames']
    extras=len(rows['B5']['order']['added'])
    amount=doc['restoration']['screenshot_bytes']/1e9
    shots=doc['restoration']['images']
    cards=''.join(bar(label,value,color,max(before,after,start,next_start))
                  for label,value,color in [('기존 설정 · 2회 평균',before,'#c0cbd7'),
                   ('시험판 · 첫 실행',start,'#ffcd8d'),('시험판 · 두 번째',next_start,'#ffcd8d'),
                   ('시험판 · 이후 3회 평균',after,'#76e0c1')])
    table=[]
    for key,stage in PHASES:
        td='border-bottom:1px solid #8695a466;padding:10px 4px;text-align:'
        a,b=avg('stock',key),avg('warm',key)
        table.append(f'<tr><td style="{td}left">{stage}</td><td style="{td}right">{a:.2f}</td>'
                     f'<td style="{td}right">{b:.2f}</td><td style="{td}right"><strong>{a-b:.2f}</strong></td></tr>')
    head=''.join(f'<th style="text-align:{side};padding:8px 4px;background:#25384b;color:#f6faff">{x}</th>'
                 for x,side in [('구간','left'),('기존','right'),('시험판','right'),('단축','right')])
    h='font-size:19px;line-height:1.6;margin:1.8em 0 .4em;font-weight:700'
    body=f"""<div style="max-width:740px;margin:0 auto;font-size:16px;line-height:1.85;word-break:keep-all;overflow-wrap:anywhere;font-variant-numeric:tabular-nums">
<p>모드 하나 고치고 확인할 때마다 게임 켜는 데 2분 넘게 걸리길래 직접 시간을 재고 손봤음. 이미 Faster USVFS랑 로딩 단축 모드를 쓰던 팩이고, 활성 모드 4,404개랑 데이터 플러그인 4,262개는 그대로 뒀음.</p>
<p>목표는 MO2랑 게임을 완전히 끈 상태에서 10초대 진입. 지금은 <strong>평소 재실행 기준 평균 {after:.2f}초</strong>까지 왔음. 아직 10초대는 멀었음.</p>
<div style="margin:24px 0;padding:22px 18px 26px;background:#142637;color:#f8fafc;border-radius:10px">
<p style="font-size:14px;margin:0 0 6px;color:#ced8e2">MO2 실행부터 메인 메뉴 조작 준비까지</p>
<p style="font-size:27px;font-weight:700;line-height:1.35;color:#76e0c1;margin:0 0 20px">{total['seconds']:.2f}초 단축 · {total['percent']:.1f}%</p>
{cards}
</div>
<p style="{h}">처음 실행할 때는 얼마나 걸리나</p>
<p>한 번은 셰이더랑 파일 목록을 만들고, 두 번째엔 목록을 독립적으로 한 번 더 만들어서 비교함. 둘이 맞아야 다음부터 재사용함. 그때도 모드 구성과 파일 변경 여부를 확인하는 시간까지 포함해서 쟀음.</p>
<p style="{h}">어디서 줄었나</p>
<table style="width:100%;border-collapse:collapse;font-size:14px;line-height:1.55"><thead><tr>{head}</tr></thead><tbody>{''.join(table)}</tbody></table>
<p style="font-size:13px;margin:7px 0 0">단위는 초. 표는 메뉴가 열린 시점까지임. 위 그래프에는 로딩 화면이 닫히고 첫 입력 처리가 준비되기까지의 시간도 포함함.</p>
<p>가장 많이 줄어든 구간이 의외로 데이터 준비 알림 이후였음. 원래 여기서만 평균 {avg('stock','data_to_menu'):.1f}초를 썼는데 시험판에선 {avg('warm','data_to_menu'):.1f}초였음. 이때 SKSE 플러그인들이 키워드를 배포하고 애니메이션을 등록하고 아이콘을 준비함. 같은 항목을 반복해서 찾는 곳에는 색인을 쓰고, 파일을 읽거나 적용 규칙을 계산하는 작업 중 독립적인 부분을 나눠서 돌렸음.</p>
<p>MO2에서는 모드 정보를 병렬로 읽고 가상 파일을 찾는 과정도 손봤음. 내 팩은 Root Builder가 매번 스크린샷 {shots:,}장까지 복사하고 있더라. 원본은 그대로 두고 번호가 붙은 스크린샷만 시작할 때 복사 대상에서 빼서 약 {amount:.2f}GB를 덜 옮겼음. 사진이 없는 팩에서는 이 부분 이득이 달라질 거임.</p>
{note}<p style="{h}">측정 조건과 실제 기록</p>
<ul style="padding-left:1.3em">
<li>Skyrim SE 1.6.1170, SKSE 2.2.8, MO2 2.5.2. 매번 MO2와 게임을 종료하고 같은 프로필과 SKSE 바로가기로 실행함. 윈도우 파일 캐시는 비우지 않았음.</li>
<li>MO2 프로세스가 생긴 시각부터 로딩 화면 종료와 첫 입력 폴링이 모두 확인될 때까지 측정함. 게임을 미리 켜 두거나 메뉴를 띄워 둔 시간은 없음.</li>
<li>기존 설정으로 처음과 마지막에 {seconds(['A1','A2'])}초. 시험판은 처음 두 번이 {seconds(['B1','B2'])}초, 그 뒤 세 번이 {seconds(WARM)}초. CPU 표본을 수집한 별도 두 번은 평균에서 제외함.</li>
<li>기존 SKSE 모듈 이름과 순서는 유지하고 일부를 수정한 빌드로 교체했음. 보조 모듈 {extras}개도 추가함. 이번 결과는 여러 변경을 같이 적용했을 때 나온 수치임.</li>
</ul>
<p style="{h}">확인한 범위와 남은 문제</p>
<p>메뉴 항목을 아래로 옮겼다가 원래 위치로 돌려 놓고 기존 세이브를 불러왔음. 세이브 로드 전후 알림 간격은 {save:.2f}초. 진입 뒤 {frames:,}프레임 간격으로 플레이어와 HUD, 조작 준비 상태를 확인했고 저장 없이 종료함. 자동 입력으로 확인했으니 실물 키보드 플레이랑은 구분해서 봐 줬으면 함.</p>
<p>초기 실험에선 메모리 확보에 실패하면 시작 중 종료되는 문제가 있어 수정했음. 일부 키워드 집계는 원래 구성에서도 실행별로 달라졌고 모든 모션과 장시간 플레이는 확인하지 못했음. 한 팩에서 나온 중간 결과라 다른 환경의 성능은 더 봐야 함. 이번 글에는 배포 파일을 첨부하지 않았음.</p>
<p>다른 대형 팩에서는 MO2부터 게임 창이 뜰 때까지랑 창이 뜬 뒤 메뉴까지 각각 얼마나 걸리는지도 궁금함.</p>
</div>"""
    if branches:
        body=body.replace('일부 키워드 집계는 원래 구성에서도 실행별로 달라졌고',counts_text(rows))
        body=body.replace('매번 MO2와 게임을 종료하고','Ryzen 7 9800X3D, Windows 11 Pro에서 매번 MO2와 게임을 종료하고')
    elif compiled:
        body=body.replace('일부 키워드 집계는 원래 구성에서도 실행별로 달라졌고',
            '이번에 원래 구성은 한 키워드 집계가 두 번 다 503건이었고 시험판은 499건 또는 503건이었음. '
            '앞서 원래 구성만 두 번 대조했을 때도 두 값이 모두 관측됐음. ')
        body=body.replace('관측됐음.  모든','관측됐음. 모든')
    return headline,body



def export(doc,folder):
    title,body=render(doc)
    version='97' if 'separate_trial_module' in doc['package'] else VERSIONS[doc['package']['files']]
    save_files(title,body,folder,version)


def save_files(title,body,folder,version):
    if not str(version).isdecimal():raise ValueError('version')
    page=('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width, initial-scale=1">'
          '<title>'+escape(title)+'</title><style>'
          'body{font-family:"Malgun Gothic",sans-serif;margin:30px auto 60px;padding:0 16px;max-width:740px;color:#213449;background:#fff}'
          'h1{font-size:clamp(22px,4vw,29px);line-height:1.45;letter-spacing:-.025em;word-break:keep-all}'
          '@media(prefers-color-scheme:dark){body{background:#101921;color:#e5edf5}}</style>'
          '</head><body><h1>'+escape(title)+'</h1>'+body+'</body></html>')
    for label,data in [('preview.html',page),('body.txt',body),('title.txt',title)]:
        f=folder/('SkyrimStartup-'+version+'-'+label)
        if not f.exists():
            with f.open('x',encoding='utf8') as out:out.write(data+'\n')
        if f.read_text(encoding='utf8')!=data+'\n':raise ValueError('existing file changed')
        print(f.name,len(data))


if __name__=='__main__':
    reports={():REPORT,('--compiled',):COMPILED,('--branches',):BRANCHES,('--pages',):PAGES}
    report=reports.get(tuple(sys.argv[1:]))
    if report is None:raise SystemExit('expected --pages, --branches, --compiled or no flag')
    export(json.loads(report.read_text(encoding='utf8')),ROOT/'dist')
