# 1.2.1.9 시험 하니스 재현

## 현재 설치본의 실행 버튼 측정

Windows Python에 `psutil`, `pywin32`, `comtypes`가 필요하다. 실행 버튼 시각은 UI Automation의 `Invoke()`를 호출하기 직전에 기록한다. MO2가 실제로 클릭을 처리하기까지의 시간도 버튼 이후 구간에 포함된다.

아래 명령은 개인용 Full 설치본 전용이다. T번호는 예시다. 실제 AppData에 접근 가능한 외부 Windows 터미널에서 `test6`의 미사용 번호와 공용 잠금 상태를 먼저 확인한다. 기존 시험을 재검사할 때는 마지막 명령만 쓴다.

```powershell
python -B -X utf8 -m startup.suite.harness.installed T332 prepare --mode installed
python -B -X utf8 -m startup.suite.harness.installed T332 run --ui 0
python -B -X utf8 -m startup.suite.harness.series G:\skyrim-build\SkyrimStartup\test6 --buttons T332 T332
```

`prepare`가 잠금을 얻고 복제본과 복구 기록을 만든다. 실행 전에 복제 프로필, 기존 Full, DevBench 제공 모드, 입력 설정과 저장 쌍을 확인한다. `--ui 0`은 MO2에서 프로필·SKSE 선택과 실행 버튼을 확인한 직후 의도한 대기 없이 호출한다. 0~120초 사이의 지연을 지정할 수 있다. 인수를 생략하면 기존 바로가기다. 창을 못 찾거나 선택이 다르면 바로가기로 대체하지 않는다. 호출이 전달됐는지 모호할 때 재클릭하지 않는다.

입력 가능 판정은 두 경로 모두 로딩 화면이 닫히고 메뉴와 SPS 입력이 확인되는 시점이다. `mo_to_ready_sec`에 창 표시·지연·버튼 확인이 모두 포함된다. `press_to_ready_sec`은 실제 호출 직전부터다. 버튼 시험은 게임 종료와 RootBuilder 정리 이후 MO2를 닫고 두 종료 코드를 보관한다. `--buttons`는 연속 범위 내의 누락, 다른 경로, 다른 월드, 비정상 종료를 통과 처리하지 않는다. 바로가기와 실험용 실행 파일의 기록은 각각 분리한다.

정상 종료·복구 도중 중단되면 그 회차의 기록과 프로세스, 공용 잠금 소유권을 확인한 후 `installed T번호 recover`를 쓴다. 알 수 없는 설정 차이와 게임이 살아 있는 상태에서는 복구를 강행하지 않는다. IED 소개 창 위치는 게임 실행 중 기록된 좌표 하나만 바뀌고 백업과 현재 파일의 지문이 일치할 때에만 되돌린다.

### 게임을 끈 채 하는 준비와 정리

2026-12-28에 회차마다 게임 없이 쓰는 시간을 줄였다. 백업, 해시, 대조하는 항목은 그대로다.

- 세이브, 진단 기록, 복제본의 해시는 `diagnostics.each`가 네 스레드로 나눠 계산한다. 하나라도 실패하면 회차가 멈춘다.
- 설치본의 파일 목록(`support/snapshot.py`)은 세이브와 진단 기록을 백업하는 동안 함께 만든다. 두 일 모두 설치본을 읽기만 한다. 백업이 실패하면 목록 만들기를 끝낸 뒤 잠금을 돌려준다.
- 잠금에 적는 변경 목록은 `support/lock_changes.ps1`이 한 번에 등록한다. 설치본을 바꾸기 전에 모두 등록하는 순서는 그대로다.
- 회차마다 게임 없이 쓰는 시간이 약 100초에서 약 45초가 됐다. 잠금부터 실행까지는 62~80초에서 17~21초, 게임이 끝난 뒤 반납까지는 29~34초에서 21~23초다. 앞은 `T549`~`T553`, 뒤는 배경 부하가 적었던 `T555`~`T565`다. 부하가 있으면 실행까지 77초까지 늘었다.
- 이 절차는 555번 회차부터 쓴다. 켜기 직전까지 읽는 파일은 같지만 읽는 순서와 시각이 달라 파일 캐시도 다를 수 있다. 554번까지의 시간과 바로 비교하지 않는다. 비교할 구성은 같은 차례에서 번갈아 잰다.

### 다른 사람이 바꾼 파일과 다시 하는 복구

- 게임을 켜기 직전에 백업한 파일의 크기와 시각을 다시 본다. 백업한 뒤에 바뀐 파일이 있으면 `others.json`에 적고 게임을 켜지 않는다. 그 변경은 되돌리지 않고 남긴다. 복구할 때도 이 파일들만 다른 것을 허용한다.
- 복구를 다시 하면 세이브도 다시 검사한다. 앞서 남긴 `saves-restored.json`이 있어도 지금 세이브가 그 기록과 다르면 멈춘다.
- 기록 파일은 `.part`에 다 쓴 다음 이름을 바꾼다. 쓰다가 멈춘 기록이 끝난 기록으로 보이지 않는다.
- 공통 가속의 대조 결과는 게임이 끝난 뒤의 로그로 판정한다(`final_log`). `logs/`에 있는 복사본은 메뉴가 뜬 때의 것이라, 세이브를 로드하면서 생긴 불일치가 들어 있지 않다.

### 해상도와 백그라운드 작업

Test 7과 개인 QHD 설치본은 회차별 `diagnostic-changes.json`에 기록된 SSE Display Tweaks 로그의 크기·해시·시각을 검사한다. 해상도 설정과 D3D 요청이 일치해야 하며 다른 해상도의 결과를 연속으로 합산하지 않는다. 개인판의 QHD 실측에서는 Photo Mode 오버레이 21장과 Wheeler 아이콘 1,890개의 처리 건수와 호환성 기록을 대조한다. 다른 해상도에서는 QHD 리사이즈를 사용하면 탈락한다.

T337부터 외부 실행기가 `workload.json`에 약 1초 간격으로 시각(Unix 초), 화면 [너비, 높이, Hz], 컴파일러별 프로세스 수, 시스템 CPU 사용률, 가용 메모리(GiB)를 순서대로 기록했다. T340부터 마지막 열에 Windows 성능 카운터를 추가했다. 실행기와 원시 기록은 빌드 루트의 `windowQhd`와 `test6`에 있다. 위 단일 실행 명령에는 외부 표본 수집이 포함되지 않는다.

재검사에서 표본이 있으면 MO2 생성부터 입력 준비까지의 간격이 2초를 넘거나 화면 모드가 달라진 회차를 거른다. 컴파일러가 보이거나 WSL 단독으로 기존 CPU 기준인 2코어(프로세스 카운터 200%)를 넘긴 회차는 저부하 연속 기록에서 제외한다. 표본이 없는 이전 회차는 시작·메뉴 CPU로만 판정하며 짧은 부하가 없었다고 확정할 수 없다. 시간 초과나 가속 미적용은 실패로 남긴다.

### QHD 로더와 진단 파일 읽기

로컬 개인판 `FFF468C7…`은 기존 글꼴 연결 두 경로를 그대로 검사한다. 추가로 `LoaderWindow1`의 두 후보와 유휴량을 `Schedule1`, `Placement1`의 프로세스·스레드, 우선순위, 실제 코어와 대조한다. 이 PC에서 OAR의 전체 방문 수는 10,174,411회다. 긴 목록과 짧은 목록 각각 처음 4,096건 이후 256건마다 한 번씩 원본과 비교했는지 확인한다.

T363처럼 시험 준비가 파일 캐시에 미치는 영향을 줄이려면 `prepare --mode installed`에 `--direct-diagnostics`를 추가한다. 이 옵션은 원본 진단 자료와 복구 사본 중 1MiB 이상을 Windows 비버퍼링 읽기로 대조한다. 마지막 블록은 실제 파일 크기만큼만 해시에 넣는다. 지원하지 않는 볼륨이나 읽기 실패 시 준비를 중단한다. 자동 대체는 하지 않는다. 다른 작업이 쓰는 중인 파일은 열리지 않을 수 있다. 새 복구 사본을 만드는 복사와 후속 스냅샷, 종료 후 복구에는 기존 버퍼링을 쓴다. 기본값은 기존 방식이다. 두 방식은 별도 연속 기록으로 평가한다. 게임 실행과 종료 후 복구는 동일하다. [실측 조건과 결과](../../../verification/mo2native/RESULTS.md#qhd-로더와-메뉴-초기화)

### QHD 후보 검증

이 PC의 Test 7 Full은 실행 중과 설치본 재검사에서 27개 설정과 모듈별 결과를 확인한다. 적용 대상 24개의 완료 기록(별도 Loader의 DataLoader 포함)과 호환 조건상 동작하지 않는 SkyPatcherForms·OarProjects·OarBatch의 기록이 하나씩 필요하다. 누락이나 중복도 실패로 처리한다. 구버전 시험에는 이 프로필 기준을 소급 적용하지 않는다.

배포본 Test 7과 동일한 INI와 새 DLL이 든 전용 빌드 디렉터리를 사용한다. `prepare --mode image-audit --candidate <경로>` 후 `run --menu-only`로 Images만 전수 대조한다. 복구 후 같은 빌드를 새 번호로 `prepare --mode image-trial --candidate <경로> --reference <전수 대조 번호>`한 뒤 `run` 또는 `run --ui 0`을 쓴다. 이 PC에서 확인한 4K 오버레이 21개, 2560×1440 화면, 활성 경로 8개를 전제한다. 공개판에 후보를 덮어쓴 뒤 감사하지 않는다. 후보 회차를 설치본 연속 기록에 포함하지 않는다. [회차별 근거](../../../verification/mo2native/buttons.json)

글꼴 수정판은 같은 실행 스레드에서 `MENU_FACES` 적용, `MENU_FACE_ROUTE` 복구, `MENU_FACE_RESULT` 결과가 순서대로 한 번씩 나와야 한다. 이 프로필은 16회 방문 중 7건 대상, 1건 대조, 6건 재사용, 글리프 49,517개와 순서 지문 `b36633e703a80ad7`이 기준이다. 첫 개인판(`03E36B30…`)은 `local=1 restored=1`만, 후속판(`DAB47CB1…`)은 `restored=1`과 함께 `local`과 `relay` 중 정확히 한 곳만 1인 경우를 인정한다. MinHook으로 돌아간 경우에는 새 연결의 성공 표본에 넣지 않는다. T343에서 같은 할당의 재시도도 실패했고 T349에서도 직접 연결이 안 될 때 문제가 재현됐다. T350에서 후속판의 SKSE 저장 공간을 이용한 연결, T351에서 직접 연결을 확인했다.

## 과거 하니스

A7–A9와 B17–B21의 최종 실행 스크립트를 보존한다. `nexus3/round6.py`, `option.py`, `control.py`, `posture.py`가 과거 로컬 템플릿을 수정한 결과를 직접 채집했다. B19 공통본과 회차별 줄 변경으로 재구성한다. `rounds.json`의 지문 두 개는 채집한 원래 파일과 경로 치환 후 재생성한 파일의 SHA-256이다. `support-sources.json`에는 외부 보조 스크립트와 로컬 입력 원본의 지문을 둔다.

| 회차 | MO2·USVFS | 로드 후 동작 |
|---|---|---|
| A7·A8 | 원본 MO2와 원본 USVFS, 시험 DLL 미배치 | 35초 대기, 일지 왕복, 별도 슬롯 저장·재로드, 설정 지문 |
| A9 | A7·A8과 동일 | 같은 저장·재로드에 NPC 자세 전후 표본 추가 |
| B17·B18 | 완료 알림 MO2, USVFS 2P.1, Suite 1.2.1.9 | 35초 대기, 일지 왕복 |
| B19 | B17·B18과 동일 | A7·A8과 동일한 저장·재로드 단계 |
| B20·B21 | B17·B18과 같은 DLL과 KID 전수 검사 INI | 35초 대기, 일지 왕복 및 KID 후보·승인 재검사 |

## 오프라인 재구성

별도 체크아웃에서 아래 명령의 인수에 회차 하나를 전달한다. 기존 회차 디렉터리를 덮어쓰지 않는다. 이 명령은 스크립트만 만들며 게임, 프로필, 로그, 바이너리를 읽거나 조작하지 않는다.

```powershell
python -B -X utf8 -m startup.suite.harness.materialize B19 --checkout .
python -B -X utf8 -m unittest discover -s tests -p test_suite_harness.py
```

## 과거 실행 환경과 입력

재구성본은 AE 1.6.1170, MO2 2.5.2와 원래 프로필 및 Save120을 전제한다. 실제 재시험은 승인된 전용 프로필의 별도 작업에서 수행한다. Windows PowerShell 5.1과 PowerShell 7.5 이상, Python 3.12 이상이 필요하다. 이 하니스가 호출하는 공용 `mo2-lock.ps1`, skyrim-devbench `session.ps1`, DevBench 게임 API, 저장소의 `startup/dispatch/observe.py`, `startup/mo2native/Exchange.ps1`은 각 원래 설치에서 제공한다. 원본에서 보존한 지문 검사로 원래 빌드·설정과의 일치 여부를 확인한다.

| 환경 변수 | 로컬 입력 |
|---|---|
| `SPS_HARNESS_MO2` | 시험용 MO2 루트 절대경로 |
| `SPS_HARNESS_PROFILE` | 시험 프로필 디렉터리 이름 |
| `SPS_HARNESS_SAVE` | 확장자를 뺀 Save120 파일명 |
| `SPS_HARNESS_SUITE` | 해당 회차 DLL과 INI를 담은 디렉터리. B20·B21은 KID 전수 검사 INI, 나머지는 일반 INI. 정확한 SHA-256은 재구성한 `common.ps1` 및 `check.py`에 있음 |
| `SPS_HARNESS_USVFS` | 2P.1 바이너리 4개 디렉터리. `verification/usvfsOptional2p/revision1/identity.json`과 대조하며 A도 백업 단계에서 후보 지문을 확인 |
| `SPS_HARNESS_LAUNCHER` | B 회차용 완료 알림 `ModOrganizer.exe` 경로. `support/identity.json`과 대조 |
| `SPS_HARNESS_AUDIT` | Beta 2 로컬 `audit.json`의 변경·삭제 경로 목록. 원본 SHA-256은 `support-sources.json`에 있음 |
| `SPS_HARNESS_FCL` | FCL 기준 디렉터리. `before-fcl.json` SHA-256은 `FC289D33E3DBF27E663FBE2D77A3DD8ABFE22E97A2145C36C6737FFBBB90FFEB`, `before-stock.json`은 `BB76C21431DFBDFB714CFC3C3786FDD50729050A5E12C056EECBC1E468256316` |
| `SPS_HARNESS_REFERENCE_WORLD` | `world_before_save.json` 기준. 원본 SHA-256은 `930A3B8871ADFB31544428D7BE615A42C4A96C56E067F57A111E8A33AE58EC3B` |

입력 지문, 시험 이름의 기존 저장 파일 부재, MO2·게임 종료, 공용 잠금 절차를 확인한다. 재생성된 진입점은 체크아웃 루트 기준 `pwsh -NoProfile -File .local/opt2p1B19/run.ps1 -Names B19`이다. 재실행 시 그 회차의 결과와 복구 자료가 없는 별도 작업 경로를 쓴다. 대기 중 파일 캐시를 비우지 않는다.

## 실패와 복구 판정

메뉴·첫 로드·재저장 결과는 `B1/complete.json`과 `B1/resave.json`에서, 보호 범위 복구와 잠금 해제는 별도의 `final.json`과 `lock-after.json`에서 확인한다. 실패하면 해당 회차의 로컬 백업, 마지막 잠금 상태와 호출의 PID·세션을 대조한다. 복구 단계가 중단되거나 예상 밖 지문이 나오면 그 단계 이후의 성공 판정을 보류하고 복구 자료를 보존한다. 복구는 등록된 원본과 비교하며 시험용 저장 페어는 옮기기 전에 파일명과 지문을 확인한다.

`backup/extra`에서 바뀌지 않은 파일은 직전 회차의 백업과 하드링크로 같은 파일을 공유한다. 한 회차의 백업을 제자리에서 고치면 다른 회차도 바뀌므로 읽기만 하고, 고쳐야 하면 복사본을 쓴다. 회차 폴더를 지워도 다른 회차의 백업은 남는다.

- B15는 메뉴 이전에 멈췄다. 기존 진단 힌트 파일을 복구하지 못했다. B16은 등록한 파일명과 지문을 잘못 비교했고 YAML 43개의 변경 전 내용이 없었다. 두 회차와 이후 보호 절차 보강은 [검증 기록](../../../verification/suitePhase3/RESULTS.md#진단-실행과-복구-한계)에 있다.
- A9에서 `B1/complete.json`, `resave.json`, `pre.json`, `post.json`의 존재를 확인했다. 최상위 `final.json`과 `lock-after.json`은 확인되지 않아 이 보존 작업에서 최종 복구를 판정하지 않았다.
- [반복 실측](../../../verification/suitePhase3/repeat.json)과 [KID 결과](../../../verification/suitePhase3/kid-order.json)는 과거 실행 자료다. 재구성 검사는 개인 경로 치환본의 지문과 Python·PowerShell 구문을 확인한다. 실제 환경에서 동작, 복구, 시간을 다시 측정하려면 위 로컬 입력이 필요하다.
