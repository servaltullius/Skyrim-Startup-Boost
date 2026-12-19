# Skyrim Startup Boost · SKSE 1.2.3.1 Test 6

**Steam Skyrim SE 1.6.1170 전용 시험 배포** · SKSE64 2.2.8, 해당 버전의 Address Library (versionlib-1-6-1170-0.bin), Windows x64 및 VC++ x64 14.50 이상이 필요합니다. 실행 파일 버전을 먼저 확인하세요. DLL은 1.5.97도 인식하지만 그 버전의 Test 6 실게임 검증은 완료되지 않았습니다. INI 첫 줄은 DLL이 인식하는 두 버전을 표시합니다. 1.5.97에서는 기존에 검증한 버전을 유지하세요. 1.7.104, GOG 및 VR은 지원하지 않습니다. Address Library가 없으면 시작 중 종료될 수 있습니다.

## 설치 및 복구

1. MO2와 게임을 종료하고 프로필, 설정과 ESS·SKSE 저장 쌍을 백업하세요. 복제한 프로필에서 프로필별 저장을 켜고 사본으로 시험하세요.
2. 기존 ActiveStartupSuite 또는 Startup Boost 본체를 해제하세요. 이 ZIP을 MO2에서 별도 모드로 설치하고 활성화하세요. 이전 INI와 병합하면 새 기능이 빠질 수 있습니다.
3. Data 탭의 SKSE/Plugins에서 ActiveStartupSuite.dll과 ActiveStartupSuite.ini 모두 새 모드가 제공하는지 확인하세요. 원본 외부 모드는 그대로 둡니다. 이 파일에는 MO2 관리자나 USVFS 교체 파일이 없습니다. 다른 옵션 설치가 필요하지 않습니다.
4. SKSE로 실행하고 SKSE 로그 폴더의 ActiveStartupSuite.log에서 SUITE_INIT1 disabled=0을 확인하세요. modules는 설정 개수입니다. SUITE_COMPAT의 active는 적용, native는 원래 처리 사용을 뜻합니다. RaceSwapper는 RDF_PROBE installed=1 또는 skipped 사유를 따로 확인하세요. mismatch, error, 충돌이나 배포 차이가 생기면 추가 저장을 멈추고 종료한 뒤 로그를 보존하세요.
5. 되돌리려면 종료 후 새 모드를 끄고 기존 모드와 설정, 백업한 ESS·SKSE 세이브 쌍을 함께 복원하세요. 모드를 제거해도 시험 중 저장한 세이브 내용은 복구되지 않습니다. 별도 설치한 구버전 MO2 옵션은 그 관리자에서 따로 복구합니다.

## 적용 범위

OAR, PGLite, Modex, RaceSwapper, Wheeler, Photo Mode 등은 선택 연동입니다. 인식한 모드와 코드 구조, CPU 기능 및 사용 가능한 메모리에 따라 적용 범위가 달라집니다. 지원을 위해 모드를 추가하거나 버전을 내릴 필요가 없습니다. HKX 미리 읽기는 가용 물리 메모리 6 GiB부터 최대 2 GiB를 사용합니다. 다른 통합 가속 모드와 중복되는 구성은 피하세요.

공식 MO2 2.5.2와 USVFS를 쓴 한 PC에서 미사용 272.288초, 본체만 설치해 97.274초였습니다. 조건별 1회이며 첫 로드는 19.590초에서 20.666초로 늘었습니다. 60초 미만은 별도 MO2 옵션에서 나온 기록입니다. 이전 연속 로드 후 강제 셀 이동 시험에서 설치·미설치 양쪽에 충돌 이력이 있습니다. 이전 진단 T165에서 응답 없음이 기록됐고 원인은 확정되지 않았습니다. 첫 실행, 하드웨어, 모드 구성에 따라 속도가 달라집니다. 기존 실측에서 KID의 HighHeel 집계가 회차에 따라 달랐습니다. 문제가 생기면 게임·SKSE·MO2 및 연동 모드 버전, 발생 단계와 개인 경로를 가린 로그를 알려 주세요. 개인 세이브는 게시하지 마세요.

## English

Test release for Steam 1.6.1170, SKSE64 2.2.8, matching Address Library and VC++ x64 14.50+. Test 6 is unverified in-game on 1.5.97. Other runtimes including 1.7.104, GOG and VR are unsupported. Back up paired saves and use a cloned profile with local saves. Disable older Boost copies. Install as a new MO2 mod with the matching DLL and INI. No manager or USVFS replacement required. Check ActiveStartupSuite.log for SUITE_INIT1 and per-feature SUITE_COMPAT decisions. Optional integrations can remain inactive after updates or with low available memory. Startup times vary. KID HighHeel totals varied in local trials. Missing Address Library can cause startup failure. On 1.5.97 keep your previously tested version. Prior forced cell transitions after repeated loads crashed both with and without the mod. Stop saving at the first fault. Exit, disable the mod and restore your profile and the backed-up ESS/SKSE pair. Removing the mod cannot undo changes already saved. Preserve sanitized logs for reports.
