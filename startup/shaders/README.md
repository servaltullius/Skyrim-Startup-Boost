# 스카이림 시작 시간 단축 통합 시험판 4

3차 통합판에 로컬 셰이더 캐시를 추가한 시험판이다. Steam Skyrim SE 1.6.1170과 MO2 2.5.2의 지정 프로필에서 검증했다. 배포용 완성판이나 다른 모드팩에서의 호환성을 검증한 빌드는 아니다.

**설치 판단** — 총 6회 비교에서 그래픽 초기화의 측정 구간은 평균 3.445초에서 0.515초로 줄었다. 전체 시작 시간은 평균 111.00초에서 114.04초로 늘고 중앙값은 109.57초에서 107.18초로 줄었다. 첫 적용 실행의 CPU 부하가 높았고, 전체 시작 시간 단축은 입증되지 않았다. 이 묶음은 지정된 환경에서 재현 시험을 위한 선택지다. 평소 구성 교체는 권하지 않는다.

## 적용 범위

- 이번 변경은 Community Shaders 1.4.7의 특정 빌드만 지원한다. manifest.json의 community_shaders와 실제 CommunityShaders.dll의 SHA-256을 대조한다. 같은 버전이라도 다른 빌드면 셰이더 기능은 동작하지 않는다. 원래의 Community Shaders와 그래픽 설정을 유지한다.
- 기존 Faster USVFS 0.5.7.2-pr99-alpha.9, SKSE 2.2.8과 Address Library, Open Animation Replacer 3.0.2, Spell Absorption Rework, SkyPatcher 6.4.1.0, Compass Navigation Overhaul 2.2.0, Infinity UI와 KID 3.4.0.1 및 선행 모드를 유지한다. manifest.json의 stock은 원래 파일 해시를 나타낸다. 주문 규칙 등 개인 수정 사항이 있으면 그대로 덮어 설치하지 않는다.
- MO2의 usvfs_x64.dll은 모든 프로필과 실행 도구에 공통으로 적용된다. 3차판과 같은 파일이므로 이미 적용했다면 MO2 본체용 DLL은 교체할 필요가 없다. 별도 셰이더 패치나 성능 측정용 도구와 동시에 적용한 경우는 시험하지 않았다.
- 3차판에서 도입한 OAR 사전 탐색은 시작 중에 추가되는 새 폴더를 놓칠 수 있다. 애니메이션 파일을 생성하는 도구를 모두 종료하고 실행한다. 로딩 중 셰이더나 모드 파일도 수정하지 않는다.

## 캐시가 동작하는 방식

입력 장치가 준비되기 전, 해당 Community Shaders 빌드가 메인 스레드에서 요청한 유틸리티 셰이더에만 적용한다. 원래 설정과 컴파일러를 사용한다. CS 빌드, 컴파일러, 파일명, 원문, 매크로 순서와 값, 플래그, 진입점, 대상 모델, 실제로 해석된 include 내용과 전처리 결과를 확인한다. 새 셰이더나 변경된 입력은 원래대로 컴파일한다. 전처리와 컴파일이 읽은 공통 파일이 다르거나 오류가 나면 해당 결과를 새로 저장하지 않는다. 입력 준비 시 원래 호출 경로를 복구한다.

첫 실행은 로컬 파일을 만드는 시간이 들어간다. 이후 실행에서는 셰이더 입력을 다시 검증하고 결과가 있으면 재사용한다. 캐시는 Windows 계정의 `%LOCALAPPDATA%\SkyrimStartupShaders-v1.bin` 한 파일이다. 프로필별로 분리되지 않으며 입력이 같은 경우에만 재사용한다. 용량 상한은 32 MiB, 항목 상한은 1,024개다. 오래된 항목이 많이 쌓여 새 결과를 저장하지 못하거나 캐시가 의심될 때는 게임 종료 후 이 파일을 다른 곳으로 옮겨 다음 실행에 새로 만든다. 다른 사람이 만든 캐시 파일은 사용하지 않는다.

SkyrimStartupShaders.log에서 CSSTART1의 마지막 숫자는 시작 시 읽은 항목 수다. CSEND1의 처음 다섯 숫자는 총 요청, 일반 경로로 넘긴 수, 재사용, 컴파일, 신규 항목 수다. 마지막에서 두 번째 값은 저장 여부다. 새 항목이 없으면 false가 정상이다. SKSE/Plugins/SkyrimStartupShaders.audit 표시 파일은 비교 실험용이며 평상시 설치하지 않는다.

## 설치

1. Manual.zip을 MO2 밖에서 푼다. 최상위 묶음은 소스와 MO2 본체용 파일도 포함한다.
2. 게임과 MO2 및 그 인스턴스로 시작한 도구를 모두 종료한다. ModOrganizer.exe 옆의 원본 usvfs_x64.dll을 별도 폴더에 백업한다. manual/usvfs_x64.dll만 그 자리에 복사한다. x86 DLL은 그대로 둔다. 기존 통합판의 DLL 해시가 manifest.json의 suite.usvfs_hash와 일치하면 프로그램 파일은 그대로 사용하고 원본 백업을 보관한다.
3. 안에 든 MO2.zip을 시험 프로필의 별도 모드로 설치한다. 이전 통합 시험 모드와 중복되는 개별 시험 모드는 끈다. 원래 모드보다 우선하도록 설정하고 아래 파일이 새 모드에서 제공되는지 확인한다. overwrite에 동명 파일이나 KID-Startup.audit, OARStartup.reference가 있으면 시험에 영향을 준다.
4. 평소처럼 SKSE로 실행한다. SkyrimStartupShaders.log에서 앞의 설명대로 캐시 생성 또는 재사용 여부를 확인한다. OpenAnimationReplacer.log에서 OARD1 한 줄과 두 기본 프로젝트의 OARB1 true를 확인한다. OARD1의 수치는 폴더 수, 파일 등 비폴더 항목 수, 발견한 루트 수, 백그라운드 탐색 시간(ms), 결과 회수 및 확인 시간(ms), 경로 순서 지문이다. OARDfallback은 기존 탐색으로 돌아갔다는 뜻이다. 세이브에서 자주 쓰는 동작과 마법 효과도 확인한다.

## 복구

게임과 MO2의 모든 도구를 종료한다. 3차 통합판으로 복귀할 때는 4차 모드를 끄고 기존 3차 모드를 켠다. 공통 DLL은 같다. 시험 전으로 돌아갈 때는 통합 시험 모드를 끄고 MO2를 종료한 뒤 보관해 둔 원본 usvfs_x64.dll을 복구한다. 시험판을 끄면 캐시는 읽히지 않는다. 필요할 경우 게임 종료 후 위의 캐시 파일 하나만 별도로 보관하거나 제거한다. 새 ESP나 애니메이션 생성 작업은 없다.

## 파일과 소스

| SKSE/Plugins 아래 파일 | 용도 |
|---|---|
| SkyrimStartupShaders.dll | 시작 시 Community Shaders의 반복 컴파일 결과를 재사용한다. |
| OpenAnimationReplacer.dll | 시작 시 폴더 탐색을 겹쳐 실행하고, 프로젝트별 경로 색인과 묶음 갱신을 적용한다. |
| SkyPatcher/spell/SpellAbsorptionRework/SpellAbsorptionRework.ini | 같은 흡수 방지 플래그를 설정하는 규칙을 통합한다. |
| CompassNavigationOverhaul.dll | 초기 고정 대기를 줄인다. |
| po3_KeywordItemDistributor.dll | 키워드 판정 후보를 색인한다. |
| SkyrimLoadTrace.dll | 반복적인 INI 읽기를 줄이고 시작 시 가상 폴더 검색 결과 재사용을 제어한다. |

OAR 원저자는 Ersh다. [원본 3.0.2](https://github.com/ersh1/OpenAnimationReplacer/tree/db3cf0b552c273fb9140a6ecca296e5e88717dfa)의 이름과 플러그인 버전을 유지한다. 실제 사용한 수정본은 manifest.json의 suite.oar와 OARD1으로 구분한다. 최종 소스는 source/oar에 있다. C++ 소스에 이미 변경 사항이 들어 있다. 패치를 다시 적용하지 않는다. 수정 내역은 source/startup/batch/oar.patch와 source/startup/perf/discovery.patch에 있다. 라이선스는 원본 소스와 모드 내부 Docs/OARBatch/licenses에 있다.

작업 공간에서 다시 빌드할 경우 x64 Visual Studio 개발 셸, Windows SDK, CMake, vcpkg와 Ninja를 준비한다. 기존 startup/batch/build.ps1을 먼저 실행한 뒤 python -X utf8 startup/perf/discovery.py, ninja -C .local/oarOut -f Discovery.ninja src/OpenAnimationReplacerDiscovery.dll 순서로 실행한다. 설치용 이름은 OpenAnimationReplacer.dll이다. 대조용 빌드, 주문 검증 DLL, CPU 계측 DLL과 개인 세이브는 설치 묶음에서 제외했다.

## 셰이더 클라이언트 빌드

소스는 source/startup/shaders에 있다. 작업 공간에서 기존 CommonLibSSE-NG와 종속 라이브러리를 준비하고 x64 Visual Studio 개발 셸에서 startup/trace/build-msvc.ps1의 CommonLibRoot, DirectXMathInclude, DirectXTKRoot, SpdlogRoot에 로컬 경로를 전달하고 -StartupShaders를 지정한다. 설치 묶음에는 개인 캐시와 검증용 표시 파일, 게임 세이브와 원본 셰이더를 넣지 않았다.
