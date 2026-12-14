# 모드팩 시작 시간 단축 통합 시험판 3

Steam Skyrim SE 1.6.1170과 MO2 2.5.2에서 확인한 로컬 시험판이다. 2차 통합판의 파일을 모두 포함하며 OpenAnimationReplacer.dll만 새로 빌드했다. 게임과 MO2의 메모리 주소나 모드 순서를 바꾸는 설치 작업은 없다. 공개 배포 또는 장시간 플레이 검증은 하지 않았다.

## 변경점과 주의 사항

게임이 입력 장치를 준비한 뒤 별도 작업이 data/meshes 트리를 한 번 훑어 Open Animation Replacer와 Dynamic Animation Replacer의 최상위 폴더 위치를 찾는다. 각 모드의 조건 파일 해석, 우선순위 결정, 애니메이션 등록과 미리 읽기는 기존 시점에 처리한다. 탐색 결과는 한 번만 쓰고 다음 실행에 넘기지 않는다.

- 시작 도중에는 애니메이션 모드를 추가하거나 폴더를 편집하지 않는다. 탐색 실패, 경로 변경 감지, 빈 결과나 발견한 폴더 소실 시 기존 탐색을 사용한다. 탐색 후 새로 생긴 폴더나 순간적인 변경은 잡아내지 못할 수 있다. 실행 중 파일을 생성하는 도구와 함께 쓸 때는 2차 통합판으로 돌아가고 도구가 끝난 뒤 게임을 다시 시작한다.
- 모드팩에서 확인한 구성은 Faster USVFS 0.5.7.2-pr99-alpha.9, SKSE 2.2.8과 Address Library, Open Animation Replacer 3.0.2, Spell Absorption Rework, SkyPatcher 6.4.1.0, Compass Navigation Overhaul 2.2.0, Infinity UI와 KID 3.4.0.1이다. 원래 모드와 선행 모드, 설정을 유지한다.
- manifest.json의 stock에서 원본 파일 해시를 확인한다. 수정한 주문 규칙을 덮거나 버전이 다른 환경에 그대로 설치하면 결과가 달라질 수 있다. MO2의 usvfs_x64.dll은 모든 프로필과 실행 도구에 공통으로 적용된다.

## 설치

1. Manual.zip을 MO2 밖에서 푼다. 최상위 묶음은 소스와 MO2 본체용 파일도 포함한다.
2. 게임과 MO2 및 그 인스턴스로 시작한 도구를 모두 종료한다. ModOrganizer.exe 옆의 원본 usvfs_x64.dll을 별도 폴더에 백업한다. manual/usvfs_x64.dll만 그 자리에 복사한다. x86 DLL은 그대로 둔다. 기존 통합판의 DLL 해시가 manifest.json의 suite.usvfs_hash와 일치하면 프로그램 파일은 그대로 사용하고 원본 백업을 보관한다.
3. 안에 든 MO2.zip을 시험 프로필의 별도 모드로 설치한다. 1차·2차 통합 시험 모드와 중복되는 개별 시험 모드는 끈다. 원래 모드보다 우선하도록 설정하고 아래 파일이 새 모드에서 제공되는지 확인한다. overwrite에 동명 파일이나 KID-Startup.audit, OARStartup.reference가 있으면 시험에 영향을 준다.
4. 평소처럼 SKSE로 실행한다. OpenAnimationReplacer.log에서 OARD1 한 줄과 두 기본 프로젝트의 OARB1 true를 확인한다. OARD1의 수치는 폴더 수, 파일 등 비폴더 항목 수, 발견한 루트 수, 백그라운드 탐색 시간(ms), 결과 회수 및 확인 시간(ms), 경로 순서 지문이다. OARDfallback은 기존 탐색으로 돌아갔다는 뜻이다. 세이브에서 자주 쓰는 동작과 마법 효과도 확인한다.

## 복구

게임과 MO2의 모든 도구를 종료한다. 2차 통합판으로 복귀할 때는 3차 모드를 끄고 기존 2차 모드를 켠다. 공통 DLL은 같다. 시험 전으로 돌아갈 때는 통합 시험 모드를 끄고 MO2를 종료한 뒤 보관해 둔 원본 usvfs_x64.dll을 복구한다. 새 ESP나 애니메이션 생성 작업은 없다.

## 파일과 소스

| SKSE/Plugins 아래 파일 | 용도 |
|---|---|
| OpenAnimationReplacer.dll | 시작 시 폴더 탐색을 겹쳐 실행하고, 프로젝트별 경로 색인과 묶음 갱신을 적용한다. |
| SkyPatcher/spell/SpellAbsorptionRework/SpellAbsorptionRework.ini | 같은 흡수 방지 플래그를 설정하는 규칙을 통합한다. |
| CompassNavigationOverhaul.dll | 초기 고정 대기를 줄인다. |
| po3_KeywordItemDistributor.dll | 키워드 판정 후보를 색인한다. |
| SkyrimLoadTrace.dll | 반복적인 INI 읽기를 줄이고 시작 시 가상 폴더 검색 결과 재사용을 제어한다. |

OAR 원저자는 Ersh다. [원본 3.0.2](https://github.com/ersh1/OpenAnimationReplacer/tree/db3cf0b552c273fb9140a6ecca296e5e88717dfa)의 이름과 플러그인 버전을 유지한다. 실제 사용한 수정본은 manifest.json의 suite.oar와 OARD1으로 구분한다. 최종 소스는 source/oar에 있다. C++ 소스에 이미 변경 사항이 들어 있다. 패치를 다시 적용하지 않는다. 수정 내역은 source/startup/batch/oar.patch와 source/startup/perf/discovery.patch에 있다. 라이선스는 원본 소스와 모드 내부 Docs/OARBatch/licenses에 있다.

작업 공간에서 다시 빌드할 경우 x64 Visual Studio 개발 셸, Windows SDK, CMake, vcpkg와 Ninja를 준비한다. 기존 startup/batch/build.ps1을 먼저 실행한 뒤 python -X utf8 startup/perf/discovery.py, ninja -C .local/oarOut -f Discovery.ninja src/OpenAnimationReplacerDiscovery.dll 순서로 실행한다. 설치용 이름은 OpenAnimationReplacer.dll이다. 대조용 빌드, 주문 검증 DLL, CPU 계측 DLL과 개인 세이브는 설치 묶음에서 제외했다.
