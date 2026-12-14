"""Preview and pasteable HTML. No game, installation or account data."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from startup.kit.resources import DIST, DIRECT, OUT, checked, json_load, require, sha
from startup.post.progress import render, save_files


def notes(effect):
    def reduction(k):
        m=effect[k]
        require(len(m['pairs'])==3 and max(m['pairs'])<0 and
                abs(m['optimized_mean']-m['baseline_mean']-m['mean_change'])<.000005,'pair timing')
        return -m['mean_change']
    all_time=reduction('mo_to_ready')
    resource=reduction('both')
    return (
        'MO2가 게임을 띄우기 전에 종료된 시험도 있었음. 그때 설정을 확인하는 중 힙 손상이 감지돼서 그 회차는 통째로 제외했음. '
        '다른 시험에서 게임을 닫은 뒤에 같은 오류가 난 기록도 있었음. 원인은 확정 못 했고 이번엔 MO2에서 추가로 설정을 미리 읽던 기능을 빼고 다시 쟀음. '
        '이번 9번에는 해당 프로그램의 오류나 응답 없음 기록이 없었지만 드문 오류는 더 확인해야 함.',
        '이번에 따로 비교한 두 모드는 Photo Mode와 Floating Subtitles임. '
        '포토 모드 화면에 쓰는 이미지들을 동시에 읽고 그래픽 자원은 원래 순서대로 만들었음. '
        '자막은 같은 키에 여러 항목이 생길 때만 묶어서 저장하게 바꿈. '
        '이 두 변경을 적용하기 전후로 실행 순서를 바꿔 가며 세 쌍을 쟀음. '
        f'전체 실행은 평균 {all_time:.2f}초 줄고, 두 모드가 알림을 처리하는 구간은 합계 {resource:.2f}초 줄었음. '
        '전체 단축량에 이 시간이 포함됨.',
        '검사용으로 원래 방식과 바꾼 방식을 한 번에 같이 돌려 봤음. '
        '그때는 두 표의 자막과 ID가 모두 일치했음. '
        '게임을 껐다 켰을 때는 원래 방식으로도 자막 표의 확인값이 매번 달라져 원인을 더 확인해야 함. '
        '실제 대화와 촬영, 다른 팩에서의 효과는 아직 확인하지 못했음.')


def variability(doc, split):
    require(split['excluded'] and len(split['builds'])==len(split['original'])==2 and
            split['builds'][0]['key']!=split['builds'][1]['key'] and
            all(r['mode']=='CACHE' and r['slot']=='one' for r in split['builds']),
            'missing excluded runs')
    entries=doc['runs']
    require([r['label'] for r in entries]==['A1','B1','B2','B3','B4','B5','B6','B7','A2'],
            'launch order')
    first,last=(entries[i]['timeline']['ready'] for i in (0,-1))
    warm=sum(r['timeline']['ready'] for r in entries[3:6])/3
    require(min(first,last)>warm,'no improvement')
    return (f'원래 팩도 실행할 때마다 편차가 있었음. 앞뒤 두 번이 {abs(first-last):.2f}초 차이였고, '
            f'둘 중 빠른 쪽과 시험판 일반 3회 평균을 비교하면 {min(first,last)-warm:.2f}초 줄었음. '
            '앞서 파일 목록을 만들 때 확인값이 달라져 두 번째 실행에서도 첫 번째 목록을 다시 만든 적이 있음. '
            '그 시도는 따로 기록하고 캐시를 재사용한 평균에서 제외했음. 그때 어떤 입력이 달라졌는지는 확인 못 했음.')


def export(folder=DIST):
    doc=checked()
    ref=json_load(DIRECT/'package.json')
    install=json_load(DIRECT/'installation.json')
    require(sha(DIST/ref['archive'])==ref['sha256']==install['sha256'] and
            install['verified'] and install['restored'],'unverified kit')
    extra=(variability(doc,json_load(DIRECT/'split.json')), *notes(json_load(OUT/'effect.json')))
    title,body=render(doc, observations=extra)
    save_files(title,body,folder,'126')


if __name__=='__main__':
    export()
