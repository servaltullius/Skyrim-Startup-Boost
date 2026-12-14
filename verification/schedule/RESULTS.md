# 55차 · 게임 초기화 스레드의 실행 우선순위

**대조 평균 61.906초, 변경 평균 61.925초로 전체 시작 시간에 이득이 없었다.** 게임이 실제 데이터를 읽고 플러그인을 부르는 스레드의 수명도 평균 35.522초에서 35.549초가 됐다. 두 번째 쌍에서만 조금 빨라졌다. 우선순위 변경을 기본 조합에 넣지 않았다.

| 실행 | 변경 | 로더 경과 | 로더 CPU | 그중 커널 CPU | 경과와 CPU의 차이 | MO2 → 조작 준비 |
|---|---|---:|---:|---:|---:|---:|
| B1 | 대조와 캐시 생성 | 38.689 | 31.719 | 7.672 | 6.971 | 67.999 |
| B2 | 끔 | 35.413 | 29.969 | 10.141 | 5.444 | 61.819 |
| B3 | 켬 | 35.672 | 30.063 | 8.141 | 5.610 | 62.054 |
| B4 | 켬 | 35.426 | 29.922 | 8.563 | 5.505 | 61.795 |
| B5 | 끔 | 35.631 | 29.672 | 8.563 | 5.959 | 61.994 |

모든 값은 초 단위다. 49차와 같은 통합판에서 B1은 이전 두 가속의 전수 검사와 초기 셰이더 준비가 포함돼 평균에서 뺐다. B2~B5에서 직전 두 가속과 메인 스레드 대기 방식은 모두 켜져 있었다. 매번 MO2와 게임을 닫고 시작했다.

- Steam 1.6.1170의 TESInitThread를 만드는 호출 한 곳에서만 시험했다. 실제로 해당 스레드가 SKSE의 데이터 준비 처리 스레드와 일치했고 메뉴 전에 끝났다. 종료 후 [GetThreadTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes)로 생성과 종료 시각, 사용자 및 커널 CPU 시간을 확인했다. 실행 시간과 CPU 시간의 차이에는 잠금, 입출력, 다른 스레드를 기다리는 시간과 스케줄링이 섞여 있다.
- 시험군에서 게임이 지정한 보통 미만의 [스레드 우선순위](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadpriority)를 보통으로 올렸다. 초기화 직전 같은 코어의 논리 프로세서들이 얼마나 비어 있었는지 보고 Windows에 [선호 프로세서](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setthreadidealprocessorex)를 지정했다. 선호 번호가 각각 7에서 11, 5에서 14로 바뀌었고 우선순위도 실제로 바뀌었다. 이 번호만으로 물리 코어 배치가 고정됐다고 볼 수 없다.
- 시스템 전원 설정, 프로세스 우선순위, 다른 프로그램과 게임 플레이 중의 스레드 설정은 건드리지 않았다. 기존 파일을 복원했으며 세이브 시험에는 사용하지 않았다.

[전체 자료](comparison.json) · [차이](effect.json) · [실험 코드](../../startup/schedule/StartupSchedule.cpp) · [검증기](../../startup/schedule/verify.py) · [후보 선택 시험](../../tests/Schedule.cpp)
