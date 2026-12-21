# Skyrim Startup Boost · SKSE 1.2.3.3 RC 1

Steam Windows x64용 배포 후보입니다. MO2에 이 ZIP을 그대로 설치하세요. MO2·USVFS 교체, 다른 모드의 DLL과 설정 변경은 필요 없습니다. VC++ x64 14.50 이상과 아래 조합을 사용하세요. Address Library 파일이 Data/SKSE/Plugins에 없으면 게임이 시작 중 종료될 수 있습니다.

| SkyrimSE.exe | SKSE64와 동봉 스크립트 | Address Library |
|---|---|---|
| 1.5.97 | 2.0.20 | version-1-5-97-0.bin |
| 1.6.1170 | 2.2.8 | versionlib-1-6-1170-0.bin |
| 1.7.104 | 2.3.1 | versionlib-1-7-104-0.bin (V5) |

1.6.640, GOG, VR과 표에 없는 버전은 지원하지 않습니다. 세 조합에서 공식 MO2 2.5.2로 메뉴 진입, 시험 셀 저장·재로드와 종료를 확인했습니다. Test 5·7의 MO2·USVFS 옵션과 함께 쓰는 경우는 이 확인 범위에 포함되지 않습니다. 모든 모드 조합이나 장기 세이브, 특정 로딩 시간을 보장하지 않습니다.

## 설치와 복구

1. 게임을 종료하고 프로필, 설정과 같은 이름의 ESS·SKSE 저장 파일 쌍을 백업하세요. %LOCALAPPDATA%\SkyrimStartup 아래 FontCache와 D3DCache가 있으면 따로 복사하세요. 복제 프로필에서 프로필별 저장을 사용하세요.
2. 이전 Boost 본체를 해제하고 새 모드로 설치하세요. MO2의 Data 탭에서 SKSE/Plugins 아래 ActiveStartupSuite.dll과 ActiveStartupSuite.ini의 최종 제공자가 모두 이 모드인지 확인하세요.
3. SKSE로 실행하세요. 문서 폴더의 My Games/Skyrim Special Edition/SKSE/ActiveStartupSuite.log에서 SUITE_INIT1 disabled=0과 SUITE_MENU1을 확인하세요. modules는 버전별 제한을 반영한 설정 수입니다. 기본값은 27이며 1.7.104에서는 26입니다.
4. 오류나 데이터 차이가 있으면 저장을 멈추고 로그를 보존하세요. 게임을 닫고 이 모드를 끈 뒤 기존 본체·설정과 백업한 저장 파일 쌍을 복원하세요. 캐시는 자동으로 지워지지 않습니다. 이전판으로 돌아갈 때 시험 후의 두 캐시 폴더를 별도 보관하고 기존 백업을 복원하세요. 이전 대규모 시험에서 반복 로드 후 강제 셀 이동 시 설치·미설치 양쪽에 충돌 이력이 있습니다.

## 모드 업데이트 후 확인

업데이트 전 로그를 복사하고, 같은 프로필로 실행해 SUITE_COMPAT 줄을 비교하세요. active는 실제 사용, verified는 비교만 완료, native는 원래 경로를 뜻합니다. missing은 대상 부재, unsupported는 구조 불일치입니다. mismatch·error 또는 different가 0보다 크면 해당 모드와 Boost 버전, 두 로그를 보존하세요. 기록이 없는 연동의 적용 여부는 알 수 없습니다.

runtime은 게임 버전 제한입니다. imports·hook은 연결 실패, memory·worker는 메모리나 작업자 준비 문제입니다. changed·lifetime·unready·unsupported_path·comparison 등도 해당 처리의 적용을 제한할 수 있습니다. OAR_PROJECTS·OAR_BATCH_START·OAR_EXIT, FCL_COMPLETION, CNO_WAIT·CNO_EXIT, KID_INDEX와 RDF_PROBE는 별도 줄도 확인하세요. installed는 연결 여부만 나타냅니다.

| 선택 연동 | 이 후보에서 확인한 내용 |
|---|---|
| Modex | 1.6.1170에서 2.2.1은 적용, 3.0.2는 원래 경로로 초기화했습니다. 다른 게임 버전에서는 ModexCells를 자동으로 건너뜁니다. |
| Keyword Item Distributor | 확인된 3.4.0 DLL에서만 전용 가속을 시도합니다. 1.6.1170에서 5.0.1은 KID_INDEX skipped=absent_or_unsupported로 표시되고 기본 처리가 동작했습니다. 5.0.1 안내에 따라 Data/KeywordItemDistributor에 규칙을 놓고 확인했습니다. Boost는 파일을 이동하지 않습니다. |
| Photo Mode · Race Distribution Framework | 3.0.4와 1.6.0의 DLL 구조가 각각 기존 검사와 달라 전용 가속 대상에서 제외됩니다. 1.7.104에서는 RaceModelProbe가 꺼집니다. |
| PGLite | 2.6.0은 DLL의 함수 참조만 확인했고 실게임 동작은 미검증입니다. 실제 적용은 PGLite 줄의 active와 used로 확인하세요. |
| Compass Navigation Overhaul | 1.5.97에서 확인된 2.2.0 DLL에만 종료 보호를 적용합니다. CompassWait를 켜고 CNO_DONE disable=0과 CNO_EXIT installed=true를 확인하세요. OAR 종료 처리와는 별개입니다. |

## English

Steam x64 release candidate for the three combinations above. Use matching SKSE scripts, Address Library and VC++ x64 14.50+. Missing Address Library can terminate startup. GOG, VR and unlisted runtimes are unsupported. Back up settings and paired ESS and SKSE saves. Use a cloned MO2 profile with local saves. Disable older copies, install this ZIP directly and verify both file providers. Leave MO2 and USVFS unchanged. Check SUITE_INIT1 and SUITE_MENU1 in ActiveStartupSuite.log. On errors, stop saving, keep both logs, disable the candidate and restore settings and paired saves.

Compare SUITE_COMPAT lines across updates. Only active indicates use. Verified means comparison only. Native means the original route ran or the integration was unavailable. Investigate mismatch, error and nonzero different. On 1.6.1170, Modex 2.2.1 and verified KID 3.4.0 used the integrations. Modex 3.0.2 and KID 5.0.1 used their own paths. KID 5.0.1 reads rules under Data/KeywordItemDistributor. ModexCells is restricted to 1.6.1170. RaceModelProbe stays off on 1.7.104. Photo Mode 3.0.4 and RDF 1.6.0 failed the offline integration checks. PGLite 2.6.0 passed only the import check. SE exit protection requires the verified CNO 2.2.0 binary, CompassWait and CNO_EXIT installed=true.

Before testing, back up FontCache and D3DCache under %LOCALAPPDATA%\SkyrimStartup. After exiting, set aside the new folders and restore those backups when rolling back. The default module count is 26 on 1.7.104 and 27 elsewhere. Check OAR_PROJECTS, OAR_BATCH_START, OAR_EXIT, FCL_COMPLETION, CNO_WAIT and CNO_EXIT separately. Tests covered isolated saves, reloads and exits. Test 5 and Test 7 manager options were outside the stock MO2 tests. Large load orders, long-term saves and performance vary. Earlier forced cell changes after repeated loads crashed both with and without Boost.
