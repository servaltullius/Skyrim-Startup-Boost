"""Forum-ready Korean report for the verified, fully closed launch comparisons."""
from html import escape
import json
import math
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.post.current import save_files,bar
from startup.post.progress import DESCRIPTIONS


def check(test):
    if not test:
        raise ValueError('Inconsistent comparison evidence')


def read(folder):
    return json.loads((ROOT/'verification'/folder/'comparison.json').read_bytes())


def values(direct,common,follow):
    def group(doc,labels):
        runs={r['label']:r for r in doc['runs']}
        check(len(runs)==len(doc['runs']) and len(set(labels))==len(labels))
        selected=[runs[x] for x in labels]
        check(all(r['menu']['controls'] and r['menu']['main'] and not r['menu']['message_box']
                  for r in selected))
        result=[r['seconds']['mo_to_ready'] for r in selected]
        check(all(math.isfinite(v) and v>0 for v in result))
        return result

    old=group(direct,['A1','A2'])
    ordinary=group(direct,direct['ordinary'])
    check(len(ordinary)==3 and direct['ordinary']==['B3','B4','B5'])
    gain=mean(old)-mean(ordinary)
    check(abs(gain-direct['reduction']['mo_to_ready']['seconds'])<0.00001)
    unchanged,improved=[mean(group(common,common[k])) for k in ('stock','extended')]
    check(abs(unchanged-improved-common['effects']['ready']['stock_minus_extended'])<0.00001)
    data=follow['runs']
    check([r['label'] for r in data]==['B'+str(i) for i in range(1,9)])
    check(all(r['loaded']==358 and r['common']==data[0]['common'] for r in data))
    check([r['roots']['method'] for r in data]==['check','check','direct','try','try','direct','direct','try'])
    chosen=[r for r in data if r['roots']['method']=='try']
    ref=group(follow,['B3','B6','B7'])
    current=group(follow,[r['label'] for r in chosen])
    check(all(b<a for a,b in zip(ref,current)))
    keys=[key for key,_ in DESCRIPTIONS]
    for row in chosen:
        check(abs(sum(row['intervals'][k] for k in keys)-row['seconds']['mo_to_ready'])<0.00001)
        check(len(row['roots']['events'])==2 and
              all((it['names'],it['queried'],it['roots'])==(4842,8,6)
                  and not it['fallback'] for it in row['roots']['events']))
    check(follow['interaction']['indices']==[0,1,0] and follow['interaction']['frames']>200)
    check(abs(mean(current)-follow['effect']['ready']['fast_mean'])<.00001)
    phases=[(description,mean(row['intervals'][k] for row in chosen)) for k,description in DESCRIPTIONS]
    return dict(old=old, ordinary=ordinary, gain=gain, setup=group(direct,['B1','B2']),
                common=(unchanged,improved),ref=ref,current=current,phases=phases)


def render(v):
    title=f"모드 4,404개 그대로 켜고 스카이림 실행 시간 줄여봄 · 최근 평균 {mean(v['current']):.2f}초"
    out=[]
    def p(body):out.append('<p style="margin:0 0 15px;line-height:1.85">'+escape(body)+'</p>')
    def h(body):out.append('<h3 style="font-size:19px;margin:28px 0 12px">'+escape(body)+'</h3>')
    def times(items):return ' / '.join(f'{s:.2f}' for s in items)
    def chart(entries):
        colors=['#f4bf8b','#79e2cf','#b8ceff','#e3b4ff','#a7dcf5']
        max_time=max(s for _,s in entries)
        out.append('<div style="margin:16px 0 20px;background:#182733;padding:1px 18px 21px;border-radius:9px">')
        for (tag,sec),color in zip(entries,colors):
            out.append(bar(tag,sec,color,max_time))
        out.append('</div>')
    out.append('<div style="max-width:740px;margin:0 auto;overflow-wrap:anywhere;word-break:keep-all">')
    a,b=mean(v['old']),mean(v['ordinary'])
    c,d=mean(v['ref']),mean(v['current'])
    p('한번 켤 때마다 몇 분씩 기다리는 게 답답해서 직접 재봤음. 목표는 MO2랑 게임을 둘 다 끈 상태에서 실행해 10초대에 메뉴를 조작하는 거. 아직 거기까진 못 갔음.')
    p(f'최근 세 번은 {times(v["current"])}초. 평균 {d:.3f}초, 가장 빠른 한 번이 {min(v["current"]):.3f}초였음.')
    h('원래 쓰던 팩이랑 직접 비교하면')
    chart([('원래 팩 · 앞뒤 두 번 평균',a),('개인용 시험판 · 준비 후 세 번 평균',b)])
    p(f'같은 팩에서 바꾸기 전이랑 원복한 뒤를 쟀더니 각각 {times(v["old"])}초였음. 시험판은 {times(v["ordinary"])}초. 평균으로 {v["gain"]:.2f}초({100*v["gain"]/a:.1f}%) 줄었고 원래 팩에서 빠른 쪽만 기준으로 해도 {min(v["old"])-b:.2f}초 줄었음.')
    p(f'목록을 만들고 대조한 첫 두 번은 {times(v["setup"])}초였고, 이 두 번이랑 CPU 분석용 실행은 위 평균에서 뺐음. 원래 팩에도 Faster USVFS랑 LoadAccel 등 단축 모드가 이미 들어 있었음.')
    h('다른 팩에서도 이만큼 줄어드나')
    x,y=v['common']
    p(f'이게 가장 궁금해서 개별 모드 DLL을 그대로 둔 구성도 따로 재봤음. 가상 파일 시스템과 공용 로딩 처리를 바꾼 쪽은 평균 {x:.2f}초에서 {y:.2f}초로 {x-y:.2f}초 줄었음. 다른 팩과 다른 PC에서도 같은 폭으로 줄어드는지는 아직 모름.')
    p('40초대 기록엔 개별 모드에서 파일 목록을 다시 만들거나 같은 데이터를 반복해서 찾는 비용을 줄인 작업도 포함됨. 모드나 데이터 플러그인을 꺼서 수를 줄이진 않았음.')
    h('최근에 더 줄인 부분')
    p(f'위 직접 비교 이후에 따로 한 시험임. Root Builder가 모드 4,842개 이름마다 활성 상태를 묻기 전에 Root 폴더가 있는지부터 봤음. 후보 8개만 확인해도 최종 6개의 경로와 순서가 같았고, 세 쌍 평균이 {c:.3f}초에서 {d:.3f}초로 줄었음. 앞의 직접 비교 결과와 단축 시간을 합산하지 않았음.')
    chart(v['phases'])
    p(f'남은 시간 중 입력 초기화부터 데이터 알림 처리가 끝날 때까지가 평균 {sum(t for _,t in v["phases"][2:4]):.2f}초임. MO2 구간을 통째로 없앤다고 가정해도 10초대에 못 들어가서 지금은 이쪽을 더 보고 있음.')
    h('어디서부터 어디까지 쟀는지')
    p('Ryzen 7 9800X3D, Windows 11, 스카이림 SE 1.6.1170, MO2 2.5.2. 활성 모드 4,404개에 데이터 플러그인 4,262개임. 매번 MO2와 게임을 모두 닫고 같은 SKSE 바로가기로 다시 실행했음. 윈도우 파일 캐시는 유지했고 재부팅 직후 기록은 따로 안 쟀음.')
    p('MO2 프로세스가 생긴 때부터 메인 메뉴가 열리고 로딩 화면이 닫힌 뒤 입력을 읽는 게 확인될 때까지임. 마지막에 자동 방향키로 메뉴 선택이 한 칸 내려갔다가 돌아오는 것과 시험 세이브 진입도 확인했음. 세이브 로딩 시간은 위 수치에 포함하지 않았음.')
    p('개발 중에 게임 로딩이 멈춘 적이 있고 MO2가 비정상 종료된 적도 있음. 관련 시간은 따로 기록하고 문제가 의심된 설정 미리 읽기 기능은 뺐음. 장시간 플레이와 다른 환경은 미검증이라 일단 한 환경에서 나온 실험 결과만 공유함.')
    out.append('</div>')
    return title,''.join(out)


def export(folder=ROOT/'dist'):
    result=values(read('catalogOnly'),read('commonLayer'),read('moactivity'))
    title,body=render(result)
    save_files(title,body,folder,'135')


if __name__=='__main__':
    export()
