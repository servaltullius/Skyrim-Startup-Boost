# Skyrim Startup Boost – SKSE | 1.2.1.10 Test 1

Skyrim SE 1.6.1170 / SKSE 2.2.8 전용입니다. Steam AE 1.6.1170 · MO2 사용자 대상 소규모 호환성 시험판입니다. 내부 파일명은 ActiveStartupSuite입니다.
실행 시간은 모드 구성과 시스템 부하에 따라 달라집니다.

필수 구성은 Address Library for SKSE Plugins의 1.6.1170용 파일(versionlib-1-6-1170-0.bin)과 Microsoft Visual C++ 재배포 패키지 x64 14.50 이상입니다. 둘 다 ZIP에 들어 있지 않습니다. Address Library가 없으면 게임이 시작 시 종료될 수 있습니다.

## 먼저 백업하세요

- 첫 실행과 매 시험 전에 게임과 MO2를 닫고 저장 파일(.ess 및 같은 이름의 .skse), 프로필, 설정, SKSE·MO2·Tullius CTD·프레임 생성 로그를 별도 위치에 복사하세요. 사용 중인 플러그인이 이전 로그를 순환 삭제할 수 있습니다.
- MO2에서 프로필을 복제하고 프로필별 세이브·INI 사용을 확인하세요. 복사한 저장 쌍이나 새 게임으로만 플레이하고 새 슬롯에 저장하세요. 같은 인스턴스의 모드 폴더와 overwrite는 공유됩니다.
- 연속 로드 후 리버우드 강제 이동 단계에서 설치·제거 양쪽 모두 충돌이 있었습니다. 원인은 미확정입니다. 재현을 시도하지 마세요. SLAC 사용자는 로드 직후와 초기화가 끝난 뒤 슬롯 및 MCM 설정을 확인하세요.
- 첫 충돌, 정지, 설정 이상 또는 화면 이상이 발생하면 추가 저장과 시험을 중단하세요. 재실행 전 로그와 발생 시점, 직전 이동·로드 순서를 보관하세요. 공개 제보에는 개인정보와 로컬 경로를 가리고 원본 덤프와 세이브를 올리지 마세요.

## MO2에서 설치 및 삭제

1. 게임을 종료하고 기존 ActiveStartupSuite 버전을 끕니다. 기존 모드의 파일을 덮어쓰지 마세요.
2. MO2의 보관 파일에서 모드 설치 버튼으로 이 ZIP을 선택하고 새 모드로 설치합니다.
3. 왼쪽에서 새 모드를 켭니다. Data 탭에서 SKSE/Plugins/ActiveStartupSuite.dll과 같은 이름의 INI가 이 모드에서 제공되는지 확인합니다.
4. 기존 SKSE 실행 항목으로 시작합니다. 별도 실행 파일, ESP, MO2 폴더 변경은 없습니다.
5. 되돌릴 때는 게임을 종료하고 왼쪽에서 이 모드를 끕니다. 시험 모드만 우클릭해 제거하고 원래 프로필과 백업한 저장 쌍으로 복귀하세요. 기존 통합판을 썼다면 그 버전만 다시 켭니다. 모드를 제거해도 시험 중 저장한 내용이 자동 복원되지는 않습니다.

## 확인과 설정

SKSE 로그 폴더의 ActiveStartupSuite.log에서 SUITE_INIT1을 확인하세요. 데이터 로더의 상세 통계는 ActiveStartupSuite.Loader.log에 기록됩니다.
설정은 이 모드의 ActiveStartupSuite.ini에서 바꾸고 게임을 다시 시작하세요. 전체 중지는 General의 Enabled=0입니다.

- DataLoader는 FasterSaveAndStartupLoading 2.0.1 기반의 시작 가속입니다. FasterSaveAndStartupLoading.dll, PluginFileMap.dll, EnableParentIndex.dll이 보이면 이 모듈을 건너뜁니다. EnableParentIndex 기능은 포함된 설정에서 꺼져 있습니다.
- AsyncGraphics는 AsyncShaderStartup 1.0.3 기반의 셰이더 처리와 NVIDIA 설정 조회 재사용입니다. AsyncShaderStartup.dll이 보이면 건너뜁니다. 화면 이상이 생기면 시험을 중단하세요.
- OarProjects의 DiscoverRoots=0은 OAR 폴더 사전 탐색을 끕니다. WheelerPixels의 Enabled=0은 아이콘 처리를 원래 방식으로 돌립니다.
- 별도로 설치한 모드의 이름을 바꾼 경우 중복 감지가 되지 않을 수 있습니다. 같은 역할을 하는 기능은 한쪽에서만 켜세요.
- PGLite, Modex, OAR, Wheeler, MO2, USVFS는 원본 그대로 사용합니다. 이 모드가 추가로 설치하지 않습니다.

## 측정 범위

4,262개 플러그인 환경에서 MO2 시작부터 메뉴 입력 준비까지 동일한 실내 세이브를 쓴 B45·B47은 146.200초에서 75.187초로 줄었습니다. 첫 세이브 로드는 18.413초와 18.474초였습니다. 부하를 통제한 반복 벤치마크는 아니며 60초 미만 연속 5회 목표는 미달입니다. 다른 환경의 결과를 보장하지 않습니다.

[시험판 릴리스와 소스](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.1.10-test.1)
