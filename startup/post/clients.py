"""Measured, single-profile startup comparison. Export only local pasteable text."""
import json
from math import isclose
from pathlib import Path
from statistics import mean
from startup.commonpack.verify import deltas,CORE,EXT,TAGS,validate_times
from startup.kit.manage import require
from startup.post.current import save_files,bar

ROOT=Path(__file__).resolve().parents[2]
PROOF=ROOT/'verification'/'portableClients'


def result(doc,coverage):
    rows=doc['runs']
    require([r['label'] for r in rows]==TAGS and doc['effects']==deltas(rows),'comparison')
    validate_times(rows)
    require(doc['configuration']['core']=='common-122-extended' and
            len(doc['plan']['core'])+len(doc['plan']['vfs'])==23 and len(doc['plan']['extra'])==8,
            'wrong setup')
    require(doc['restoration']['restored']['lease_released'] and
            not doc['health']['incidents'] and doc['health']['sessions']==9,'incomplete check')
    require(not coverage['launched'] and not coverage['installed'] and
            coverage['mod_dependencies']==dict(common=0,full=16,clients=3),'profile checks')
    known=[r for r in coverage['rows'] if 'unknown' not in r]
    require(len(coverage['rows'])==coverage['profiles'] and known and
            all(sum(row[k]['passed'] for row in known)==n for k,n in coverage['passed'].items()),
            'profile counts')
    scores={r['label']:r['seconds']['mo_to_ready'] for r in rows}
    for r in rows:
        require(r['menu']['controls'] and r['menu']['main'] and not r['menu']['message_box']
                and bool(r['consumers'])==(r['label'] in EXT) and r['matches']
                and isclose(scores[r['label']],r['timeline']['ready'],abs_tol=1e-5),'run verification')
    v=doc['effects']['ready']
    for name,group in [('stock',['A1','A2']),('core',CORE),('extended',EXT)]:
        require(isclose(v[name],mean(scores[k] for k in group),abs_tol=1e-5),'average')
    last=rows[-2]
    require(last['save']['indices']==[0,1,0] and last['save']['frames']>200,'gameplay check')
    return dict(scores=scores,mean=v,coverage=coverage['passed'],known=len(known),total=coverage['profiles'],
                save=last['seconds']['save_pre_to_post'],frames=last['save']['frames'])


def render(v):
    t=v['mean']
    a,b,c=t['stock'],t['core'],t['extended']
    samples=v['scores']
    def seconds(tags):
        return ' / '.join(f'{samples[k]:.2f}' for k in tags)
    title=f'대형팩 켜지는 시간 실험 · 공통판 {b:.1f}초에서 모드 3개 더 손보니 {c:.1f}초'
    post=['<div style="font-size:16px;line-height:1.85;word-break:keep-all;overflow-wrap:anywhere">']
    def h(msg):
        post.append(f'<h2 style="font-size:20px;margin:30px 0 8px;line-height:1.5">{msg}</h2>')
    def p(msg):
        post.append(f'<p style="margin:10px 0 16px">{msg}</p>')
    p('내가 쓰는 팩에서 시간을 많이 줄였는데 다른 팩에서도 쓸 수 있을지 궁금해서 적용 조건을 줄여 봤음. '
      '기존 단축 모드가 깔린 상태를 출발점으로 삼고, 모드팩 하나에서 같은 설정으로 총 9번 실행했음.')
    post.append('<div style="margin:20px 0;padding:8px 21px 22px;border-radius:10px;background:#182833;color:#f4f7fc">')
    post.append('<p style="font-size:14px;font-weight:bold;color:#ccd8e5">MO2 실행부터 메뉴 입력 준비까지 · 짧을수록 빠름</p>')
    for label,n,color in [('원래 쓰던 팩 · 2회 평균',a,'#cedae3'),('공통판 · 3회 평균',b,'#82caff'),
                          ('공통판 + 모드 3개 최적화 · 3회 평균',c,'#ffbf73')]:
        post.append(bar(label,n,color,a))
    post.append('</div>')
    p(f'<strong>원래 팩보다 평균 {a-c:.2f}초({100*(a-c)/a:.1f}%), 공통판만 썼을 때보다 {b-c:.2f}초 단축.</strong> '
      '게임이랑 MO2 둘 다 완전히 끈 상태에서 켰음. 미리 게임을 띄워 두거나 세이브를 먼저 불러 두지 않았음.')
    h('이번에는 뭘 바꿨나')
    p('먼저 기존 모드의 DLL을 교체하지 않는 공통판으로 MO2 가상 파일 처리와 엔진의 반복 조회를 줄였음. '
      '여기에 KID의 키워드 검색, OAR의 애니메이션 준비와 정렬, SkyPatcher가 쓰는 폼 조회를 추가로 최적화했음. '
      'KID와 OAR은 시험 DLL을 우선 적용하고 SkyPatcher는 원본을 유지했음. 세 기능을 묶어서 비교했으니 개별 모드가 각각 몇 초를 줄였는지는 별도 문제임.')
    p('기존 팩에서 모드를 빼지 않았고, 스크린샷 복사 설정도 그대로 뒀음. 다른 버전의 모드에 같은 변경을 적용할 수 있는지는 확인이 필요함.')
    h('실행별 기록')
    p(f'원본 앞뒤 2회　{seconds(["A1","A2"])}초<br>'
      f'공통판 첫 실행　{samples["B1"]:.2f}초 (평균에서 제외)<br>'
      f'공통판 일반 3회　{seconds(CORE)}초<br>'
      f'세 모드 추가 3회　{seconds(EXT)}초')
    p('원본을 앞뒤로 한 번씩 실행하고 중간에는 두 구성의 순서를 바꿔서 쟀음. '
      '메인 메뉴가 뜨고 로딩 화면이 닫힌 뒤 입력을 읽을 때까지가 기준임. '
      f'마지막 추가 구성에서 자동 방향키로 메뉴 선택을 내렸다 올렸고, 이후 시험 세이브 로드 전후에 {v["save"]:.2f}초가 더 걸렸음. 이 시간은 그래프에서 뺐음.')
    p('키워드 배포 집계 5,786줄 가운데 HighHeel 한 줄은 적용 대상 수가 499개 또는 503개로 달랐음. '
      '이전 원본 실행에서도 두 값이 모두 나왔고, 개별 아이템까지 전부 같은지는 확인하지 못했음.')
    h('다른 팩에서도 이만큼 줄어들까')
    p(f'같은 설치 폴더의 프로필 {v["total"]}개에서 파일 조건만 확인했음. 판정할 수 있던 {v["known"]}개 중 기존 개인용 전체판은 {v["coverage"]["full"]}개, '
      f'이번 세 모드 구성은 {v["coverage"]["clients"]}개가 조건에 맞았음. 나머지 {v["total"]-v["known"]}개는 활성 목록에 있는 폴더가 없어 보류했음. '
      '<strong>실제로 실행한 건 한 프로필뿐임.</strong> 다른 팩이나 PC에서 같은 단축률을 기대할 근거는 아직 없음.')
    p('환경은 9800X3D, RTX 4090, Skyrim 1.6.1170, SKSE 2.2.8, MO2 2.5.2, 활성 모드 4,404개, 활성 데이터 플러그인 4,262개임. '
      '윈도우 파일 캐시는 유지했으니 재부팅 직후 결과는 다를 수 있음.')
    p('이전 개발 과정에서 로딩 멈춤과 MO2 비정상 종료도 겪었음. 이번 9회에서 Windows에 기록된 MO2·게임 충돌이나 응답 중지 이벤트는 없었지만 장시간 플레이나 실물 키보드 입력까지 검증하지는 않았음. '
      '10~20초대는 아직 목표고, 지금은 로컬 실험 결과만 공유함.')
    post.append('</div>')
    return title,''.join(post)


def export(folder=ROOT/'dist'):
    doc,coverage=[json.loads((PROOF/(k+'.json')).read_bytes()) for k in ('comparison','profiles')]
    title,body=render(result(doc,coverage))
    save_files(title,body,folder,'145')


if __name__=='__main__':export()
