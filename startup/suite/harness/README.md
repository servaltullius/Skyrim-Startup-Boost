# 1.2.1.9 시험 하니스 재현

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

- B15는 메뉴 이전에 멈췄다. 기존 진단 힌트 파일을 복구하지 못했다. B16은 등록한 파일명과 지문을 잘못 비교했고 YAML 43개의 변경 전 내용이 없었다. 두 회차와 이후 보호 절차 보강은 [검증 기록](../../../verification/suitePhase3/RESULTS.md#진단-실행과-복구-한계)에 있다.
- A9에서 `B1/complete.json`, `resave.json`, `pre.json`, `post.json`의 존재를 확인했다. 최상위 `final.json`과 `lock-after.json`은 확인되지 않아 이 보존 작업에서 최종 복구를 판정하지 않았다.
- [반복 실측](../../../verification/suitePhase3/repeat.json)과 [KID 결과](../../../verification/suitePhase3/kid-order.json)는 과거 실행 자료다. 재구성 검사는 개인 경로 치환본의 지문과 Python·PowerShell 구문을 확인한다. 실제 환경에서 동작, 복구, 시간을 다시 측정하려면 위 로컬 입력이 필요하다.
