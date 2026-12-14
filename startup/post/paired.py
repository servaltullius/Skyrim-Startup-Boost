"""Forum-safe elapsed time measurements with a tested automatic catalog."""
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.post.current import bar,counts_text,save_files,compare,validate_times,WARM,PROFILED
from startup.kit.joint_tables import tested,DIRECT,json_load,require,digest,DIST,sha

DESCRIPTIONS=[('launcher','MO2 → 게임 생성'),('game_input','게임 → 입력 초기화'),
              ('before_listeners','입력 → 첫 데이터 알림'),('listeners','데이터 알림 처리'),
              ('remaining','메뉴 조작 준비 마무리')]


def render(doc):
    people=doc['runs']
    validate_times(people)
    groups,delta=compare(people)
    require(groups==doc['groups'] and delta==doc['reduction'] and doc['ordinary']==WARM and
            doc['profiled']==PROFILED,'unverified timings')
    rows={r['label']:r for r in people}
    a=['A1','A2']
    before=groups['stock']['mo_to_ready']['mean']
    after=groups['warm']['mo_to_ready']['mean']
    best=min(rows[x]['seconds']['mo_to_ready'] for x in WARM)
    gain=delta['mo_to_ready']
    setup=[rows[k]['seconds']['mo_to_ready'] for k in ('B1','B2')]
    def times(labels):return ' / '.join(f"{rows[k]['seconds']['mo_to_ready']:.2f}" for k in labels)
    def avg(labels,key):return mean(rows[k]['timeline'][key] for k in labels)
    require(all(abs(sum(avg(labels,key) for key,_ in DESCRIPTIONS)-v)<.00001
            for labels,v in [(a,before),(WARM,after)]),'section total')
    parts=[]
    for key,label in DESCRIPTIONS:
        old,new=avg(a,key),avg(WARM,key)
        style='border-bottom:1px solid #7e8fa659;padding:10px 4px;text-align:'
        parts.append(f'<tr><td style="{style}left">{label}</td><td style="{style}right">{old:.2f}</td>'
            f'<td style="{style}right">{new:.2f}</td><td style="{style}right"><strong>{old-new:.2f}</strong></td></tr>')
    labels=('구간','기존','시험판','단축')
    head=''.join(f'<th style="background:#284052;color:#fff;padding:9px 4px;text-align:{align}">{label}</th>'
                 for label,align in zip(labels,('left','right','right','right')))
    title=f'모드 4,404개 켠 스카이림, 실행부터 메뉴까지 평균 {before:.1f}초 → {after:.1f}초'
    bars=''.join(bar(label,v,color,max(before,after,*setup)) for label,v,color in [
        ('원래 모드팩 평균 · 2회',before,'#c9d3d9'),('시험판 첫 실행',setup[0],'#ffd092'),
        ('시험판 두 번째',setup[1],'#ffd092'),('목록 재사용 평균 · 3회',after,'#79e8ca')])
    extra=len(rows['B5']['order']['added'])
    save=rows['B5']['seconds']['save_pre_to_post']
    removed=doc['restoration']['screenshot_bytes']/1e9
    section='font-size:19px;font-weight:700;margin:1.7em 0 .4em;line-height:1.5'
    body=f"""<div style="max-width:740px;margin:0 auto;font-size:16px;line-height:1.82;word-break:keep-all;overflow-wrap:anywhere;font-variant-numeric:tabular-nums">
<p>모드 하나 바꾸고 확인하려고 스카이림 켜면 매번 2분 넘게 걸렸음. 이미 Faster USVFS랑 로딩 단축 모드를 쓰고 있던 팩이라, 실제로 어디서 기다리는지 시간을 나눠 재고 손봤음.</p>
<p>MO2랑 게임을 둘 다 완전히 끈 상태에서 SKSE 바로가기로 실행했음. 활성 모드 4,404개, 데이터 플러그인 4,262개는 유지했고 게임을 미리 띄워 두지 않았음.</p>
<div style="background:#142735;color:#f7fafb;border-radius:12px;margin:22px 0;padding:20px 18px 24px">
<p style="font-size:14px;margin:0;color:#d2dfe6">MO2 실행부터 메뉴 조작 준비까지</p>
<p style="font-size:27px;line-height:1.4;margin:4px 0 10px;font-weight:700;color:#79e8ca">{before:.2f}초 → {after:.2f}초</p>
<p style="color:#eff6fa;margin:0 0 24px">평균 {gain['seconds']:.2f}초 단축 · {gain['percent']:.1f}% 감소</p>
{bars}</div>
<p>이번에 가장 빨랐던 일반 실행은 {best:.3f}초였음. 처음 두 번은 모드 파일 목록을 새로 만들고 확인하는 과정이 들어감. 같은 구성에서 두 번 따로 검사해 결과가 일치하면 세 번째부터 확인된 목록을 재사용함.</p>
<p style="{section}">어디가 빨라졌나</p>
<p>게임이 첫 데이터 알림을 보낼 때를 기준으로 나눴음. 단위는 초, 반올림 때문에 끝자리는 조금 다를 수 있음.</p>
<table style="width:100%;border-collapse:collapse;font-size:14px;line-height:1.6"><thead><tr>{head}</tr></thead><tbody>{''.join(parts)}</tbody></table>
<p>가장 차이가 컸던 건 데이터 알림을 받은 플러그인들이 일하는 구간이었음. 키워드 배포, 모션 등록, 아이콘 준비처럼 반복되는 작업이 많아서 중복 조회를 줄이고 서로 영향이 없는 계산은 나눠서 처리했음.</p>
<p>게임 쪽은 같은 폼 ID를 수백만 번 찾는 비용을 줄이고, 문자열을 찾을 때 쓰던 보조 색인을 공유하게 했음. MO2 쪽은 실행할 때 이미 조사한 폴더를 또 훑는 일을 줄였음. 폴더가 바뀌었거나 확인을 못 하면 별도로 다시 조사함.</p>
<p>게임 실행 파일은 그대로 뒀고, 공개 소스를 수정해 빌드한 플러그인과 MO2 가상 파일 시스템을 사용했음. 기존 SKSE 모듈 이름과 순서는 유지하고 보조 모듈 {extra}개를 추가함. 이 팩에서는 스크린샷 {doc['restoration']['images']}장 약 {removed:.2f}GB를 Root Builder가 매번 게임 폴더로 복사하는 것도 줄였음. 원본 사진은 보존했음. 이 설정을 쓰면 새로 찍은 사진의 동기화 위치가 달라질 수 있음. 여러 변경을 함께 적용한 결과라 팩마다 효과가 다를 거임.</p>
<p style="{section}">어떻게 쟀나</p>
<ul><li>Ryzen 7 9800X3D, RTX 4090, Windows 11 Pro, Steam 1.6.1170, MO2 2.5.2로 한 팩에서 측정함. Windows 파일 캐시는 유지했음. 재부팅 직후는 따로 확인해야 함.</li>
<li>MO2 프로세스가 생긴 시각부터 로딩 화면이 사라지고 입력 폴링이 확인되는 시각까지 쟀음. 기존 팩은 시험 전후 {times(a)}초, 시험판 일반 실행은 {times(WARM)}초였음. CPU 계측 2회와 목록 준비 2회는 일반 실행 평균에서 제외했음.</li>
<li>메뉴에서 자동 입력으로 선택을 한 칸 내렸다 되돌리고 시험 세이브도 불러왔음. 세이브 알림 간격은 별도로 {save:.2f}초였고 HUD와 플레이어 상태를 {rows['B5']['save']['frames']:,}프레임 간격으로 확인함. 실물 키보드 입력과 장시간 플레이는 확인하지 못했음.</li></ul>
<p style="{section}">남은 문제</p>
<p>{counts_text(rows)} 별도 실험 중 시작이 멈춰 시험 게임을 강제 종료한 적도 두 번 있었음. 한 번은 두 스레드가 서로를 기다렸고, 다른 한 번은 장면 설정을 읽던 중 진행이 멎었음. 원인과 이번 구성에 미치는 영향은 아직 확인 중임.</p>
<p>목표는 여전히 완전 종료 후 10초대임. 지금은 평균 {after-20:.1f}초 이상 더 줄여야 함. 이번 글은 측정 결과 공유용이고 설치 파일은 첨부하지 않았음.</p>
<p>다른 대형 팩도 MO2에서 실행 누른 뒤 게임 창 뜨기 전이 긴지, 그다음 메뉴 뜰 때까지가 긴지 궁금함.</p></div>"""
    return title,body


def export(folder=DIST):
    doc=tested()
    ref=json_load(DIRECT/'package.json')
    require(sha(DIST/ref['archive'])==ref['sha256'],'missing kit')
    title,body=render(doc)
    save_files(title,body,folder,'113')


if __name__=='__main__':export()
