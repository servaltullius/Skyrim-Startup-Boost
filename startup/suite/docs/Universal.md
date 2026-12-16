# Skyrim Startup Boost – SKSE | 1.2.1.14 Test 4

**두 게임 버전에서 같은 ZIP을 사용합니다.** Steam 실행 파일에 맞는 SKSE와 Address Library를 설치하세요.

| SkyrimSE.exe | SKSE64 | Data/SKSE/Plugins에 필요한 Address Library |
|---|---|---|
| 1.5.97.0 | 2.0.20 | version-1-5-97-0.bin |
| 1.6.1170.0 | 2.2.8 | versionlib-1-6-1170-0.bin |

Windows x64, VC++ x64 재배포 패키지 14.50 이상이 필요합니다. 다른 실행 파일은 지원하지 않습니다.
Address Library가 없으면 시작 중 종료될 수 있습니다. 게임 버전을 바꾸거나 두 DLL을 설치할 필요는 없습니다.

## 설치

1. 게임과 MO2를 종료하고 세이브(.ess와 .skse 쌍), 프로필, 설정, SKSE와 충돌 로그를 백업하세요.
   MO2에서 프로필을 복제하고 프로필별 INI와 세이브를 켜세요. 복사본이나 새 게임으로만 시험하세요.
2. 기존 ActiveStartupSuite나 Boost Test 1·2·3를 끄세요. MO2에서 이 ZIP을 새 모드로 설치하고 체크하세요.
   기존 모드와 병합하지 마세요. 게임·모드 원본이나 MO2 프로그램을 교체하지 않습니다.
3. Data 탭에서 SKSE/Plugins/ActiveStartupSuite.dll과 ActiveStartupSuite.ini의 제공자를 확인하세요.
   SKSE로 실행해 로그 폴더의 ActiveStartupSuite.log에서 SUITE_INIT1 disabled=0을 확인하세요.
   modules 값은 설정상 켜진 수입니다. 실제 적용은 모듈별 로그로 확인하세요.

## 기능과 호환성

두 버전에서 같은 19개 기능을 요청합니다. 게임 내부 처리와 글꼴 캐시는 런타임에 맞춰 선택합니다.
외부 모드 연동은 해당 모드가 있고 지원하는 파일과 코드가 일치해야 동작합니다.
이 플러그인을 위해 아래 모드를 추가로 설치하거나 기존 버전을 낮출 필요는 없습니다.

- KID 3.4.0과 SkyPatcher 6.4.1은 각 게임에 맞는 원본 변형을 사용하세요.
- Open Animation Replacer 3.0.2, Faster Cell Lookup 1.7.2, Compass Navigation Overhaul 및 Wheeler는
  지원하는 파일 지문에서만 연동합니다. 버전 표기가 같아도 파일이 다를 수 있습니다.
- FasterSaveAndStartupLoading.dll, PluginFileMap.dll, EnableParentIndex.dll과 AsyncShaderStartup.dll은
  충돌을 피하기 위해 감지 시 해당 통합 기능을 건너뜁니다. 이름을 바꿔 중복 설치하지 마세요.
- 별도 MO2 및 USVFS 옵션은 이 본체의 19개 기능에 포함되지 않습니다.
  기존 Test 1 Full 안의 AE 전용 본체 ZIP은 이 파일과 함께 설치하지 마세요.

## 제한과 제거

호환성 시험판입니다. 대형 모드팩별 성능과 장시간 플레이, 모든 세이브 설정 유지는 보장하지 않습니다.
1.5.97과 OAR 3.0.2에서 보고된 종료 충돌 두 경로에 대한 수정을 포함합니다.
OAR의 메뉴 사전 로드 설정은 그대로 두세요. 이 수정은 OarProjects를 켜고 지원하는 OAR DLL 및 게임 코드가 확인된 경우에만 작동합니다.
ActiveStartupSuite.log에서 OAR_EXIT installed=true를 확인할 수 있습니다.
기본 사전 로드에서는 ActiveStartupSuite.exit.log에 dummy detached 두 줄과 engine stopped가 순서대로 기록됩니다.
종료 후에도 새 CrashLogger 기록을 확인하세요. 1.5.97은 격리 프로필에서 저장·재로드와 정상 종료를 확인했습니다.
1.6.1170 대형 모드팩에서 두 옵션을 함께 적용한 저부하 5회 평균은 59.945초입니다.
60초 미만은 2회였습니다. 모드팩과 파일 캐시 상태에 따라 달라집니다.
FCL 최적화가 일시적 오류로 설치되지 않으면 원복 상태와 코드 지문을 확인하고 한 번만 재시도합니다.
지원되는 FCL에서 FCL_COMPLETION installed=1과 FCL_DONE joined=1, disable=0을 확인하세요.
이전 AE 시험에서 연속 로드 후 콘솔 강제 이동 시 설치·미설치 양쪽에서 충돌했습니다.
SLAC 슬롯 설정은 재로드 직후 4회에서 일부 조회되지 않았고 12초 후 재조회에서는 모두 확인됐습니다. 충돌·설정 이상이 생기면 추가 저장 없이 종료하고 로그를 보관하세요.
모드를 체크 해제한 뒤 이번 모드만 제거하고 원래 프로필과 백업한 세이브 쌍으로 복귀하세요.
모드를 제거해도 플레이 중 세이브에 저장된 내용은 자동으로 복구되지 않습니다.

Original suite code: GPL-3.0-or-later. See THIRD_PARTY_NOTICES.txt for source and component licenses.
