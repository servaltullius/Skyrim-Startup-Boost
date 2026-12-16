# Skyrim Startup Boost – SKSE · MO2 옵션

**일치하는 전용 환경에서만 전체 적용 권장.** Steam Skyrim 1.5.97 + SKSE64 2.0.20 또는 1.6.1170 + SKSE64 2.2.8, 해당 게임 버전의 Address Library, Windows x64, .NET Framework 4.8, VC++ x64 14.50 이상 및 USVFS용 x86 14.44 이상이 필요합니다. MO2 2.5.2와 USVFS 0.5.7.2-pr99-alpha.9의 시험 빌드와 파일이 다르면 기본판만 사용하세요. 버전 표시가 같아도 파일이 다를 수 있습니다. 최신판을 다운그레이드하지 마세요.

## 받을 파일

- Full 파일 하나에 본체 설치 ZIP과 두 옵션을 적용하는 BoostManager.exe가 있습니다. 두 버전 모두 같은 Test 4 본체를 사용합니다. Test 1·2·3 본체는 체크 해제한 뒤 교체하세요. 옵션 관리자는 검증된 Test 1 그대로이므로 화면에는 TEST 01이 표시됩니다. 이미 5/5라면 다시 적용하지 마세요.
- USVFS 또는 MO2 단독 파일은 해당 옵션만 고르는 경우에 사용합니다. 본체는 따로 설치합니다. Full과 단독판을 중복 실행하지 마세요.
- 이 압축 전체를 MO2에 설치하지 마세요. Sources와 Dependencies는 개발용입니다.

## 설치

1. 모든 게임, MO2, 편집기와 외부 도구를 닫습니다. 첫 실행과 매 시험 전에 ESS·SKSE 저장 쌍, 설정과 SKSE·MO2·CTD·프레임 생성 로그를 다른 곳에 백업하세요. 진단 기록이 순환 삭제될 수 있습니다.
2. 배포 압축을 MO2 및 게임 밖의 쓰기 가능한 짧은 로컬 경로에 풉니다. 기존 MO2와 같은 이름의 파일을 직접 덮어쓰지 마세요. 이 도구는 코드 서명이 없습니다. 출처와 SHA-256을 확인하고 신뢰할 수 없거나 실행이 차단되면 기본판만 사용하세요.
3. BoostManager.exe에서 실제 사용할 ModOrganizer.exe를 고르거나 창으로 끌어 놓습니다. 바로가기 대신 실제 파일을 선택하세요. 경로와 버전 검사 결과를 확인하고 ‘옵션 적용’을 누릅니다. 이 MO2를 공유하는 모든 프로필과 외부 도구에 적용됩니다. 별도 MO2 복사본이 있으면 다른 복사본에는 적용되지 않습니다. 네트워크·연결 폴더는 지원하지 않습니다. 모드팩의 별도 mods·profiles·게임 경로를 지정할 필요가 없습니다.
4. Full 5/5, USVFS 4/4, MO2 1/1을 확인하세요. 0과 완료 사이 숫자가 나오면 게임을 실행하지 말고 ‘원본 복구’를 먼저 누르세요. 원본 백업은 MO2 안 SkyrimStartupBoost.backup-v1에 유지됩니다. 관리자와 백업을 지우거나 수정하지 마세요.
5. MO2에서 프로필을 복제하고 로컬 세이브와 INI를 확인합니다. 기존 통합판과 섞지 말고 이름 끝이 -MO2.zip인 파일만 새 모드로 설치·활성화하세요. SKSE/Plugins/ActiveStartupSuite.dll과 INI의 제공자를 확인합니다. 옵션 도구는 본체를 자동 활성화하지 않습니다. 복사한 저장 쌍이나 새 게임, 새 슬롯으로만 시험하세요.

## 원본 복구와 중단

게임·MO2와 외부 도구를 닫고 같은 관리자에서 같은 ModOrganizer.exe 선택 → ‘원본 복구’ → 0개 적용 확인. 전체 적용은 5개를 한 번에 복원합니다. MO2 업데이트와 모드팩 패치 전에도 먼저 복구하세요. 본체까지 제거하려면 MO2 왼쪽 목록에서 해당 시험 모드만 끄고 제거합니다. 원래 프로필과 백업 세이브로 복귀하세요. 이 도구는 세이브나 모드 설정을 되돌리지 않습니다.

설치 중 중단되면 다시 상태를 확인하고 부분 적용이면 원본 복구를 실행하세요. 알 수 없는 파일, 손상된 백업, 쓰기 권한 문제는 강제로 덮어쓰지 않습니다. 실행을 멈추고 원래 모드팩의 동일 버전 복구본과 대조하세요. 이전 실험용 관리자를 썼다면 먼저 그 버전에서 복원하세요.

연속 로드 뒤 콘솔 강제 이동 단계에서 기본판 설치·제거 양쪽 모두 종료 사례가 있습니다. 원인 미확정입니다. SLAC 장비 슬롯과 MCM 설정은 로드 직후와 초기화 후 확인하세요. 첫 충돌·정지·설정 이상에 추가 저장 및 시험을 중단하고 재실행 전에 로그를 보관하세요. 경로와 개인정보를 가린 발췌만 공유하세요. 전체 적용은 단기 실게임 시험만 했으며 장시간 안정성, 다른 모드팩과 모든 외부 도구 호환성 및 60초 이내 시작은 보장하지 않습니다.

## Sources

본체 소스는 Boost-1.2.1.14-Sources.zip과 Boost-Dependencies-1.2.1.10.zip을 함께 사용하세요. 기존 Test 1 태그는 옵션과 의존성용입니다.

[Release and corresponding sources](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.1.10-test.1). The two option source archives are MO2-Refresh-Sources-B431433C54.zip and USVFS-2P.1-Sources-CDA6FB205B.zip. BoostManager source and generated pins are in Docs/Manager. Build with the x64 .NET Framework C# compiler using the included build_options.py and the pinned candidate binaries. See NOTICE.md and the included licenses. Original BoostManager code is GPL-3.0-or-later. External components retain their licenses.

English · Close MO2, games and tools. Back up settings, logs and paired saves. Extract outside MO2. Select the actual ModOrganizer.exe in BoostManager, verify the path and apply. Use only the inner -MO2.zip in MO2. All profiles sharing this installation are affected. Restore originals before updating MO2. Stop on first error. Use copies only.
