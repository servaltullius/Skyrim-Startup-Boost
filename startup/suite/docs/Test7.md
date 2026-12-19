# Skyrim Startup Boost · SKSE 1.2.3.2 Test 7

Steam Windows x64용 시험판입니다. Full을 받았다면 압축을 풀고 안의 -MO2.zip만 MO2에 설치하세요. MO2·USVFS 옵션은 바깥 README.md의 별도 설치·복구 절차를 따르세요. 아래 조합과 VC++ x64 14.50 이상이 필요합니다. 표의 파일이 Data/SKSE/Plugins에 실제로 보여야 합니다. Address Library가 없으면 시작 중 종료될 수 있습니다.

| SkyrimSE.exe | SKSE64와 동봉 스크립트 | Address Library |
|---|---|---|
| 1.5.97 | 2.0.20 | version-1-5-97-0.bin |
| 1.6.1170 | 2.2.8 | versionlib-1-6-1170-0.bin |
| 1.7.104 | 2.3.1 | versionlib-1-7-104-0.bin (V5) |

## 설치와 복구

1. 게임과 MO2를 종료하고 프로필, 설정, ESS와 같은 이름의 SKSE 저장 파일을 백업하세요. 복제한 프로필에서 프로필별 저장을 사용하세요.
2. 이전 Boost 본체를 해제하고 이 ZIP을 MO2에 새 모드로 설치하세요. Data 탭에서 ActiveStartupSuite.dll과 ActiveStartupSuite.ini를 모두 이 모드가 제공하는지 확인하세요. 게임, MO2, USVFS, 연동 모드 원본은 그대로 두세요.
3. SKSE로 실행해 ActiveStartupSuite.log에서 SUITE_INIT1 disabled=0과 SUITE_MENU1을 확인하세요. modules는 설정상 켠 항목 수입니다. 선택 모드가 없거나 구조가 바뀌면 해당 연동을 건너뛸 수 있습니다.
4. 충돌이나 데이터 차이가 생기면 추가 저장을 멈추고 로그를 보존하세요. 게임을 종료하고 시험 모드를 끈 뒤 기존 본체와 설정을 복구하세요. 시험 중 변경된 저장 내용은 모드를 꺼도 남으므로 백업한 저장 쌍을 함께 복원하세요.

## 검증 범위

- 1.5.97에서 Compass Navigation Overhaul 2.2.0의 확인된 DLL 한 종류에만 종료 보호를 적용합니다. CompassWait가 켜져 있어야 합니다. CNO_DONE의 disable=0과 CNO_EXIT installed=true, 종료 후 ActiveStartupSuite.compass.log를 확인하세요. 대기 처리의 복구가 실패하면 종료 보호도 건너뜁니다. 설치 로그가 없을 때는 보호가 적용됐다고 판단하지 마세요. OAR 3.0.2의 종료 처리는 별개입니다.
- 1.7.104의 초기화 대기, 작업 배치, 글꼴, INI, 자식 참조와 VM 경로에 버전별 검사를 적용합니다. 글꼴 캐시 파일은 fonts-170104-v1.bin입니다. RaceModelProbe는 이 버전에서 꺼집니다. 대규모 구성의 선택 연동과 VM 대기 작업이 많은 경우는 검증 범위 밖입니다. 특히 Modex가 설치된 1.7.104에서는 TESFile 처리 검증 전까지 이 모드의 INI에서 [ModexCells]의 Enabled를 0으로 두는 것을 권합니다.
- 격리된 MO2의 시험 셀에서 저장·재로드와 종료를 확인했습니다. 개인 모드팩이나 장기 세이브의 성능과 안정성은 달라질 수 있습니다. 이전 대규모 시험에서 반복 로드 후 강제 셀 이동 시 미설치·설치 양쪽에서 충돌한 이력이 있습니다.
- 외부 모드 업데이트 후 각 연동의 지속 적용이나 향후 게임 버전 지원은 보장하지 않습니다. GOG, VR 및 표에 없는 런타임은 지원하지 않습니다.

## English

Steam prerelease. If using Full, extract it first and install only the inner -MO2.zip in MO2. Follow the outer README for the separate MO2 and USVFS options. Use the matching runtime, SKSE including its scripts, Address Library and VC++ x64 14.50+ listed above. Missing Address Library can terminate startup. Back up paired saves and settings. Use a cloned MO2 profile with local saves. Disable previous copies and install this ZIP separately. Check both providers and the startup log. To roll back, disable the mod and restore the previous configuration and paired saves.

The SE termination guard is limited to the verified Compass Navigation Overhaul 2.2.0 binary with CompassWait enabled. A missing CNO_EXIT installation message means protection is unconfirmed. On 1.7.104 the RaceSwapper probe remains disabled. For Modex users on 1.7.104 we recommend leaving ModexCells off pending TESFile integration testing. Optional integrations can fall back to native behavior after updates. Isolated save and reload checks do not establish large-load-order performance or long-term stability. Earlier forced cell transitions after repeated loads crashed both with and without Boost. Keep diagnostic logs and stop saving if a fault occurs.
