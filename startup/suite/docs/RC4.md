# Skyrim Startup Boost · SKSE 1.2.3.6 RC 4

Steam Windows x64용 배포 후보입니다. MO2에 이 ZIP을 그대로 설치하세요. MO2·USVFS 교체, 다른 모드의 DLL과 설정 변경은 필요 없습니다. VC++ x64 14.50 이상과 아래 조합을 사용하세요. Address Library 파일이 Data/SKSE/Plugins에 없으면 게임이 시작 중 종료될 수 있습니다.

| SkyrimSE.exe | SKSE64와 동봉 스크립트 | Address Library |
|---|---|---|
| 1.5.97 | 2.0.20 | version-1-5-97-0.bin |
| 1.6.1170 | 2.2.8 | versionlib-1-6-1170-0.bin |
| 1.7.104 | 2.3.1 | versionlib-1-7-104-0.bin (V5) |

1.6.640, GOG, VR과 표에 없는 버전은 지원하지 않습니다. 모드 연동별 지원 조건은 아래와 같습니다. 모든 조합이나 장기 세이브, 특정 로딩 시간을 보장하지 않습니다.

## 설치와 복구

1. 게임을 종료하고 프로필, 설정과 같은 이름의 ESS·SKSE 저장 파일 쌍을 백업하세요. %LOCALAPPDATA%\SkyrimStartup 아래 FontCache와 D3DCache가 있으면 따로 복사하세요. 복제 프로필에서 프로필별 저장을 사용하세요.
2. 이전 Boost 본체를 해제하고 새 모드로 설치하세요. MO2의 Data 탭에서 SKSE/Plugins 아래 ActiveStartupSuite.dll과 ActiveStartupSuite.ini의 최종 제공자가 모두 이 모드인지 확인하세요.
3. SKSE로 실행하세요. 문서 폴더의 My Games/Skyrim Special Edition/SKSE/ActiveStartupSuite.log에서 SUITE_INIT1 disabled=0과 SUITE_MENU1을 확인하세요. modules는 버전별 제한을 반영한 설정 수입니다. 기본값은 27이며 1.7.104에서는 26입니다.
4. 오류나 데이터 차이가 있으면 저장을 멈추고 로그를 보존하세요. 게임을 닫고 이 모드를 끈 뒤 기존 본체·설정과 백업한 저장 파일 쌍을 복원하세요. 캐시는 자동으로 지워지지 않습니다. 이전판으로 돌아갈 때 시험 후의 두 캐시 폴더를 별도 보관하고 기존 백업을 복원하세요. 이전 대규모 시험에서 반복 로드 후 강제 셀 이동 시 설치·미설치 양쪽에 충돌 이력이 있습니다.

## 모드 업데이트 후 확인

Boost 설정은 그대로 두세요. 게임의 공통 데이터 로딩과 각 모드 전용 처리는 독립적으로 동작합니다. 이전에 지원하던 코드 구조가 유지되면 그 경로를 사용합니다. 구조나 데이터 형식이 달라지면 해당 전용 처리만 쉬고 모드의 원래 기능을 사용합니다. 모드 자체의 업데이트 안내와 의존성은 별도로 따라야 합니다.

업데이트 전 로그를 복사하고, 같은 프로필로 실행해 SUITE_COMPAT 줄을 비교하세요. active는 실제 사용, verified는 비교만 완료, native는 원래 경로를 뜻합니다. missing은 대상 부재, unsupported는 구조 불일치입니다. mismatch·error 또는 different가 0보다 크면 해당 모드와 Boost 버전, 두 로그를 보존하세요. 기록이 없는 연동의 적용 여부는 알 수 없습니다.

runtime은 게임 버전 제한입니다. imports·hook은 연결 실패, memory·worker는 메모리나 작업자 준비 문제입니다. changed·lifetime·unready·unsupported_path·comparison 등도 해당 처리의 적용을 제한할 수 있습니다. OAR_PROJECTS·OAR_BATCH_START·OAR_EXIT, FCL_COMPLETION, CNO_WAIT·CNO_EXIT, KID_INDEX와 RDF_PROBE는 별도 줄도 확인하세요. installed는 연결 여부만 나타냅니다.

공통 가속은 같은 실행의 ActiveStartupSuite.Loader.log에서 확인하세요. PluginFileMap, BSStringPoolFast, DynamicCastCache의 SUMMARY at kDataLoaded 줄에 on이 있고, reads 또는 hits와 checks가 0보다 크며 MISMATCHES 0인지 확인하세요. PluginFileMap의 pageErrors와 iatTamper도 0이어야 합니다. 이 수치는 게임 전체의 작업량입니다. 특정 모드의 속도 향상은 따로 측정해야 합니다.

문자 변환은 SUITE_TEXT에 따로 표시합니다. 전용 처리를 사용했는지는 아래 항목의 checked와 used가 모두 양수이고 different가 0인지 확인하세요. KID 3.4.0은 KID_INDEX와 KID_DONE으로 확인합니다. 설치만으로 실행 결과를 알 수 없으며, 처리 횟수는 절약 시간과 다릅니다.

| 모드 | 적용 범위 |
|---|---|
| Modex 2.2.1 및 3.0.2 | 1.6.1170의 셀 목록 생성에 cell_stream을 사용합니다. MODEX_CONNECT는 연결 실패와 재시도 기록입니다. |
| KID 3.4.0 및 5.0.1 | 3.4.0은 기존 전용 인덱스를 사용합니다. 5.0.1은 1.6.1170에서 플러그인 소속 조건으로만 구성된 ANY 그룹을 plugin_filter로 처리합니다. 다른 조건과 키워드 배포는 KID에 맡깁니다. |
| Photo Mode 2.0.3.1 및 3.0.4 | 구버전의 오버레이는 wic, 최신판의 시작 아이콘은 wic_icons입니다. 새 아이콘 처리는 1.6.1170에서만 적용합니다. 두 경로 모두 준비 시 가용 물리 메모리와 페이지 파일 여유가 각각 6 GiB 이상이어야 합니다. 새 버전에서 필요할 때 읽는 오버레이는 Photo Mode가 직접 처리합니다. |
| PGLite | 2.6.0은 DLL의 함수 참조만 확인했고 실게임 동작은 미검증입니다. 실제 적용은 PGLite 줄의 active와 used로 확인하세요. |
| Compass Navigation Overhaul | 1.5.97에서 확인된 2.2.0 DLL에만 종료 보호를 적용합니다. CompassWait를 켜고 CNO_DONE disable=0과 CNO_EXIT installed=true를 확인하세요. OAR 종료 처리와는 별개입니다. |

## English

Steam x64 release candidate for the three combinations above. Use matching SKSE scripts, Address Library and VC++ x64 14.50+. Missing Address Library can terminate startup. GOG, VR and unlisted runtimes are unsupported. Back up settings and paired ESS and SKSE saves. Use a cloned MO2 profile with local saves. Disable older copies, install this ZIP directly and verify both file providers. Leave MO2 and USVFS unchanged. Check SUITE_INIT1 and SUITE_MENU1 in ActiveStartupSuite.log. On errors, stop saving, keep both logs, disable the candidate and restore settings and paired saves.

Compare SUITE_COMPAT lines across updates. Only active indicates use. Verified means comparison only. Native means the original route ran or the integration was unavailable. Investigate mismatch, error and nonzero different. On 1.6.1170, Modex 2.2.1 and verified KID 3.4.0 used the integrations. Modex 3.0.2 and KID 5.0.1 used dedicated cell and file filter paths. KID 5.0.1 reads rules under Data/KeywordItemDistributor. ModexCells is restricted to 1.6.1170. RaceModelProbe stays off on 1.7.104. Photo Mode 3.0.4 used dedicated icon processing. Its new integration and the KID file filter are restricted to 1.6.1170. RDF 1.6.0 failed the offline integration check. PGLite 2.6.0 passed only the import check. SE exit protection requires the verified CNO 2.2.0 binary, CompassWait and CNO_EXIT installed=true.

In ActiveStartupSuite.Loader.log, check the kDataLoaded summaries for PluginFileMap, BSStringPoolFast and DynamicCastCache. Look for on, nonzero reads or hits and checks, MISMATCHES 0 and no pageErrors or iatTamper. These are game-wide counters.

The dedicated routes are cell_stream (Modex, 1.6.1170), plugin_filter (KID file-only ANY groups), and wic_icons (Photo Mode startup icons). Earlier releases retain the previous KID index and Photo Mode overlay paths. A compatible call can move across updates. If its ABI or inputs change, the plugin handles that operation. SUITE_TEXT counts conversions separately and does not prove dedicated acceleration.

Before testing, back up FontCache and D3DCache under %LOCALAPPDATA%\SkyrimStartup. After exiting, set aside the new folders and restore those backups when rolling back. The default module count is 26 on 1.7.104 and 27 elsewhere. Check OAR_PROJECTS, OAR_BATCH_START, OAR_EXIT, FCL_COMPLETION, CNO_WAIT and CNO_EXIT separately. In-game tests used Full with USVFS 2P.1 and MO2 2.5.2 (Refresh on 1.5.97 and 1.6.1170, stock on 1.7.104). These covered isolated saves, reloads and exits. The RC 4 core alone was not tested in game. Large load orders, long-term saves and performance vary. Earlier forced cell changes after repeated loads crashed both with and without Boost.
