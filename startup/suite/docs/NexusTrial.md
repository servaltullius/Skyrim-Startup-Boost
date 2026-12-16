# ActiveStartupSuite 1.2.1.7 시험판

Skyrim SE 1.6.1170 / SKSE 2.2.8 전용입니다. 공개 배포 전 호환성 확인용입니다.
실행 시간은 모드 구성과 시스템 부하에 따라 달라집니다.

필수 구성은 Address Library for SKSE Plugins의 1.6.1170용 파일(versionlib-1-6-1170-0.bin)과 Microsoft Visual C++ 재배포 패키지 x64 14.50 이상입니다. 둘 다 ZIP에 들어 있지 않습니다. Address Library가 없으면 게임이 시작 시 종료될 수 있습니다.

## MO2에서 설치 및 삭제

1. 게임을 종료하고 기존 ActiveStartupSuite 버전을 끕니다. 기존 모드의 파일을 덮어쓰지 마세요.
2. MO2의 보관 파일에서 모드 설치 버튼으로 이 ZIP을 선택하고 새 모드로 설치합니다.
3. 왼쪽에서 새 모드를 켭니다. Data 탭에서 SKSE/Plugins/ActiveStartupSuite.dll과 같은 이름의 INI가 이 모드에서 제공되는지 확인합니다.
4. 기존 SKSE 실행 항목으로 시작합니다. 별도 실행 파일, ESP, MO2 폴더 변경은 없습니다.
5. 되돌릴 때는 게임을 종료하고 왼쪽에서 이 모드를 끕니다. 이전 통합판을 쓰던 경우 그 버전만 다시 켭니다.

## 확인과 설정

SKSE 로그 폴더의 ActiveStartupSuite.log에서 SUITE_INIT1을 확인하세요. 데이터 로더의 상세 통계는 ActiveStartupSuite.Loader.log에 기록됩니다.
설정은 이 모드의 ActiveStartupSuite.ini에서 바꾸고 게임을 다시 시작하세요. 전체 중지는 General의 Enabled=0입니다.

- DataLoader는 FasterSaveAndStartupLoading 2.0.1 기반의 시작 가속입니다. FasterSaveAndStartupLoading.dll, PluginFileMap.dll, EnableParentIndex.dll이 보이면 이 모듈을 건너뜁니다. EnableParentIndex 기능은 포함된 설정에서 꺼져 있습니다.
- AsyncGraphics는 AsyncShaderStartup 1.0.3 기반의 셰이더 처리와 NVIDIA 설정 조회 재사용입니다. AsyncShaderStartup.dll이 보이면 건너뜁니다. 화면 이상이 생기면 이 섹션의 Enabled=0으로 확인하세요.
- OarProjects의 DiscoverRoots=0은 OAR 폴더 사전 탐색을 끕니다. WheelerPixels의 Enabled=0은 아이콘 처리를 원래 방식으로 돌립니다.
- 별도로 설치한 모드의 이름을 바꾼 경우 중복 감지가 되지 않을 수 있습니다. 같은 역할을 하는 기능은 한쪽에서만 켜세요.
- PGLite, Modex, OAR, Wheeler, MO2, USVFS는 원본 그대로 사용합니다. 이 모드가 추가로 설치하지 않습니다.
