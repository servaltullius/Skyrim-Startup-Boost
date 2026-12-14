"""Create an offline preview and a pasteable HTML fragment from the verified runs."""
from html import escape
from pathlib import Path
from statistics import mean
import json

ROOT=Path(__file__).resolve().parents[2]
REPORT=ROOT/'verification/reference/comparison.json'
TITLE='모드 4,404개 켜고 스카이림 시작 135초 → 56초까지 줄여봄'


def render(record):
    rows=record['runs']
    if [r['label'] for r in rows]!=['A1','B1','B2','B3','B4','A2']:raise ValueError('reference order')
    old,new=[rows[0],rows[5]],rows[2:5]
    if new[-1]['navigation']['selection']!=[0,1,0] or not new[-1]['save']['hud']:raise ValueError('game checks')
    def avg(group,key='mo_to_ready'):
        return mean(r['seconds'][key] for r in group)
    orig=avg(old)
    acc=avg(new)
    times=' → '.join(f'{r["seconds"]["mo_to_ready"]:.2f}' for r in rows)
    bars=[]
    for label,s,color in [('기존 구성 · 2회 평균',orig,'#91a4bb'),('통합판 · 셰이더 캐시 생성 1회',rows[1]['seconds']['mo_to_ready'],'#e2ad64'),('통합판 · 캐시 생성 후 3회 평균',acc,'#42c7ad')]:
        bars.append(f'<p style="margin:15px 0 5px;color:#eff5fa;font-size:14px">{label}　<strong>{s:.2f}초</strong></p>'
                    f'<div style="background:#304258;border-radius:4px"><div style="width:{100*s/orig:.3f}%;background:{color};height:12px;line-height:12px;border-radius:4px;font-size:1px">&nbsp;</div></div>')
    stages=[]
    for label,key in [('MO2 → 게임 실행','mo_to_game'),('게임 실행 → 입력 초기화','game_to_input'),('입력 초기화 → 데이터 알림','input_to_data'),('데이터 알림 → 메뉴 열림','data_to_menu')]:
        a,b=avg(old,key),avg(new,key)
        stages.append('<tr>'+''.join(f'<td style="border-bottom:1px solid #8695a6;padding:8px 4px;text-align:{align}">{value}</td>' for value,align in [(label,'left'),(f'{a:.2f}','right'),(f'{b:.2f}','right'),(f'<strong>{a-b:.2f}</strong>','right')])+'</tr>')
    return f"""<div style="max-width:740px;margin:0 auto;font-size:16px;line-height:1.8;word-break:keep-all;overflow-wrap:anywhere">
<p>모드팩 건드릴 때마다 재실행에 2분씩 걸리길래 10초대 진입을 목표로 직접 재봤음. 기존에 Faster USVFS랑 로딩 단축 모드를 쓰던 상태에서 시작했고, 일단 <strong>평균 {orig:.2f}초에서 {acc:.2f}초</strong>까지 줄었음. 10초대는 아직 멀었음.</p>
<div style="margin:22px 0;padding:21px 19px 24px;background:#172637;color:#f1f7fd;border-radius:12px">
<p style="font-size:13px;color:#c0cfe1;letter-spacing:.04em;margin:0 0 7px">MO2 실행부터 메인 메뉴 조작 준비까지</p>
<p style="font-size:28px;color:#6be0c9;font-weight:bold;line-height:1.3;margin:0 0 18px">{orig-acc:.2f}초 단축 · {(1-acc/orig)*100:.1f}%</p>
{''.join(bars)}
</div>
<p><strong>어디서 줄었나</strong></p>
<table style="width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums"><thead><tr>{''.join(f'<th style="background:#304258;color:#ffffff;padding:8px 4px;text-align:{align}">{name}</th>' for name,align in [('구간','left'),('기존','right'),('통합판','right'),('단축','right')])}</tr></thead><tbody>{''.join(stages)}</tbody></table>
<p style="font-size:13px">단위는 초. 구간표는 메뉴가 열리기까지고, 위 그래프에는 이후 입력 확인과 로딩 화면 종료까지 약 0.02초도 포함함.</p>
<p>가장 많이 줄어든 건 <strong>데이터 준비 알림 후 메뉴가 뜨기까지 약 45초</strong>. 그때 SKSE 플러그인들이 키워드 배포, 애니메이션 등록, 아이콘과 셀 목록 준비 같은 작업을 함. 같은 데이터를 여러 번 찾는 부분은 색인을 만들고, 파일만 먼저 읽을 수 있는 작업은 게임 로딩 중에 같이 돌렸음.</p>
<p>MO2 쪽은 가상 파일 목록을 만들고 읽는 과정도 손봤음. 내 환경에서는 Root Builder가 시작마다 스크린샷 288장까지 복사하고 있어서 번호가 붙은 스크린샷 PNG만 복사 대상에서 뺐음. 사진은 전부 보존했고, 이 부분의 이득은 팩마다 다를 거임.</p>
<p><strong>측정 조건</strong></p>
<ul style="padding-left:1.3em">
<li>Skyrim SE 1.6.1170, MO2 2.5.2, 활성 모드 4,404개, 활성 플러그인 4,262개. 같은 프로필로 게임과 MO2를 매번 완전히 닫고 실행함.</li>
<li>MO2 프로세스 생성부터 로딩 화면 종료와 첫 입력 확인을 둘 다 만족할 때까지 쟀음. 윈도우 파일 캐시는 비우지 않았고 세이브 로드 시간은 따로 봤음.</li>
<li>기존 1회 → 통합판 첫 실행 1회 → 반복 3회 → 원복 1회 순으로 <strong>{times}초</strong>. 재부팅 뒤 다른 회차에는 반복 실행도 약 64초 나왔음.</li>
<li>기존 SKSE 모듈 이름과 순서는 유지했고 일부를 수정 빌드로 교체하고 보조 모듈 7개를 추가함. 여러 변경을 합친 결과임.</li>
</ul>
<p><strong>어디까지 확인했나</strong></p>
<p>실제로 메뉴에서 방향키로 선택을 바꿨고 시험 세이브를 불러와 플레이어와 HUD까지 확인했음. 세이브 로드 전후 알림 간격은 {new[-1]['seconds']['save_pre_to_post']:.2f}초. 저장 없이 종료한 뒤 원래 파일, 프로필과 사진을 대조했음.</p>
<p>원본에서도 일부 키워드 집계가 실행마다 달랐고, 별도의 폴더 순회 실험은 게임이 종료돼 폐기했음. 모든 레코드와 장시간 플레이, 다른 모드팩 호환성은 아직 확인 중임. 지금은 개인 환경에서 얻은 중간 결과고 배포용 파일은 올리지 않음.</p>
<p>다른 대형 팩에서는 MO2 실행 후 게임 창이 뜨기까지랑, 창이 뜬 다음 메뉴가 뜨기까지 중에 어디가 더 오래 걸리는지도 궁금함.</p>
</div>"""


if __name__=='__main__':
    content=render(json.loads(REPORT.read_text('utf8')))
    preview=('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
             '<title>'+escape(TITLE)+'</title><style>body{margin:28px auto;padding:0 16px;max-width:740px;font-family:Malgun Gothic,sans-serif;color:#273545}h1{font-size:clamp(21px,4vw,30px);line-height:1.45;word-break:keep-all} @media(prefers-color-scheme:dark){body{background:#0e1722;color:#e3edf5}}</style></head>'
             '<body><h1>'+escape(TITLE)+'</h1>'+content+'</body></html>')
    for name,text in [('preview.html',preview),('body.txt',content)]:
        p=ROOT/'dist'/('SkyrimStartup-36-'+name)
        if p.exists() and p.read_text('utf8')!=text+'\n':raise ValueError('different prior draft')
        if not p.exists():p.write_text(text+'\n',encoding='utf8')
        print(name,len(text))
