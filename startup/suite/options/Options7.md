# Skyrim Startup Boost · Test 7 옵션 설치와 원본 복구

| 다운로드 파일 | 내용 | 적용 확인 |
|---|---|---|
| **Boost-Full-Test7.zip** | 1.2.3.2 본체 ZIP + MO2 Refresh와 USVFS 2P.1을 함께 적용하는 BoostManager.exe | 5/5 |
| Boost-MO2-Test7.zip | MO2 Refresh만 적용하는 관리자 | 1/1 |
| Boost-USVFS-Test7.zip | USVFS 2P.1만 적용하는 관리자 | 4/4 |
| Skyrim-Startup-Boost-SKSE-1.2.3.2-test.7-MO2.zip | 본체만 설치하거나 한 가지 옵션과 조합할 때 사용 | DLL과 INI 제공자 확인 |

Full은 하나만 받으세요. **전체 압축을 MO2에 설치하지 마세요.** 옵션은 검증된 Test 5 관리자를 그대로 사용해 화면에 TEST 05가 표시됩니다. 이미 5/5라면 본체만 교체하세요. Full과 단독 관리자를 섞지 마세요.

## 지원 범위

- 본체는 Windows x64, Steam Skyrim 1.5.97 / 1.6.1170 / 1.7.104와 각각 SKSE64 2.0.20 / 2.2.8 / 2.3.1 및 동봉 스크립트, 해당 Address Library, VC++ x64 14.50 이상이 필요합니다. [본체 설치와 제한 사항](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.3.2-test.7/startup/suite/docs/Test7.md)을 먼저 확인하세요. 1.7.104에서 Modex를 쓰면 [ModexCells]의 Enabled를 0으로 두는 것을 권합니다.
- 옵션은 확인된 MO2 2.5.2와 공식 번들 USVFS 또는 0.5.7.2-pr99-alpha.9만 지원합니다. .NET Framework 4.8이 필요하며 USVFS를 포함하는 Full과 USVFS 단독판에는 VC++ x86 14.44 이상도 필요합니다. 파일이 다르면 다운그레이드나 강제 교체 없이 본체만 사용하세요. 옵션은 같은 MO2를 쓰는 **모든 프로필과 외부 도구**에 영향을 줍니다.
- Test 7의 격리 저장·재로드·종료 11회는 공식 MO2에서 본체로 측정했습니다. Full의 장시간 안정성, 모든 모드팩 호환성과 60초 이내 시작은 보장하지 않습니다. 반복 로드 후 강제 셀 이동에서 설치·미설치 모두 충돌한 이력이 있습니다. 이상 시 저장을 멈추고 로그를 보관하세요.

## 설치

1. 게임, MO2와 외부 도구를 닫고 프로필, 설정, ESS·SKSE 저장 쌍과 로그를 백업하세요. 게임·MO2 밖의 쓰기 가능한 짧은 로컬 경로에 압축을 풉니다. 네트워크·연결 폴더는 지원하지 않습니다. 코드 서명이 없는 도구이므로 배포처와 SHA256.txt를 확인하고 신뢰할 수 없거나 차단되면 본체만 사용하세요.
2. 옵션을 사용할 때만 BoostManager.exe에서 실제 ModOrganizer.exe를 선택하세요. 경로와 검사 결과를 확인하고 ‘옵션 적용’을 누릅니다. 위 표의 수량과 일치하는지 확인하세요. 일부만 적용됐으면 실행 전에 원본을 복구하세요. MO2 폴더의 SkyrimStartupBoost.backup-v1과 관리자를 보존하세요.
3. MO2에서 프로필을 복제하고 로컬 세이브와 INI를 확인하세요. 이전 본체를 끄고 **이름 끝이 -MO2.zip인 파일만** 새 모드로 설치·활성화하세요. 관리자가 본체를 자동으로 설치하지 않습니다. 기존 INI와 병합하지 마세요. Data 탭에서 ActiveStartupSuite.dll과 INI 제공자를 확인한 뒤 저장 사본이나 새 게임으로 시험하세요.

## 복구와 업데이트

MO2·모드팩 업데이트 전과 옵션 제거 시 게임, MO2와 외부 도구를 닫고 같은 관리자로 같은 ModOrganizer.exe를 선택해 ‘원본 복구’ 후 적용 0개를 확인하세요. 파일이나 백업이 인식되지 않으면 수동 덮어쓰기를 중지하고 원래 배포본과 대조하세요. 본체는 MO2에서 끄고 이전 모드와 설정 및 저장 쌍을 따로 복구하세요.

## English and sources

Full contains the Test 7 core ZIP and the unchanged TEST 05 manager for both options. Single-option packages contain only their respective manager and documentation. Extract outside MO2 and the game. Back up profiles, settings and paired saves. Close all games, MO2 and tools. Optional, unsigned managers require the verified MO2 2.5.2 files with bundled or alpha.9 USVFS and .NET Framework 4.8 in addition to core requirements. Full and USVFS also require VC++ x86 14.44+. Select the real ModOrganizer.exe and apply only on a match. All profiles sharing it are affected. Skip reapplying at 5/5. Install only the inner -MO2.zip via MO2 in a cloned profile. Keep SkyrimStartupBoost.backup-v1. Restore originals with the same manager before updates or if only partially applied. Disable the core separately. The 11 runtime runs used stock MO2.

[Release and sources](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.2-test.7) · Use the tagged source with Boost-Dependencies-1.2.3.1.zip for the core. The corresponding option sources are MO2-Refresh-Sources-B431433C54.zip and USVFS-2P.1-Sources-CDA6FB205B.zip. See Docs/NOTICE.md, licenses and Docs/Manager for the original manager source, pins and build script. Original manager code is GPL-3.0-or-later. Third-party licenses apply.
