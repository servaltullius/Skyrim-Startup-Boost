# Skyrim 시작 시간 개선

- 최신 사용자 결정과 [작업일지](작업일지.md)의 첫 절을 먼저 확인한다. 현재 구조와 재개 방법은 [통합 본체 인수인계](HANDOFF_PHASE2_ASTRA.md)에 있다. 배포 기준은 RC 9 Full(본체 1.2.3.8, 도우미 6)이다. 본체는 RC 8과 같다. 공개 여부는 인수인계의 "현재 상태"에서 확인한다. [설치 안내](startup/suite/options/Full.md), [본체 지원 범위](startup/suite/docs/RC8.md), [본체 검증](verification/suitePhase3/RESULTS.md#rc-8-full-본체-1238), [도우미 검증](verification/suitePhase3/RESULTS.md#rc-9-full-도우미-6)을 따른다. RC 4부터 RC 7까지는 본체 1.2.3.6을 함께 쓴다. 과거 연구 구성, 개인판, 배포 후보의 측정값을 구분한다.
- 사용자는 2026-12-21에 배포를 먼저 하고 시작 시간을 더 줄이는 일은 배포 이후로 미뤘다. 모드 전용 가속은 원본 처리와 결과를 대조한 근거가 있을 때만 추가한다. 코드 구조를 확인할 수 없는 모드 버전은 그 모드의 원래 처리에 맡긴다.
- 본체는 Data 루트에 통합 SKSE DLL과 INI만 두고 다른 모드의 DLL을 교체하지 않는다. MO2 실행 파일 1개와 USVFS 파일 4개는 Full의 도우미가 백업한 뒤 바꾸는 선택 옵션이다. 1.7.104의 기본값은 MO2 원본 유지다. 개발 빌드와 패키지는 소스 밖의 별도 빌드 루트에 둔다.
- 실사용 프로필에는 배포본이 아닌 개인판이 있다. 개인판의 MO2와 DLL을 배포 ZIP에 넣지 않는다. 복구 방법은 로컬 작업일지의 "개인판과 복구"에 있다. [개인 권장 구성](startup/suite/docs/Personal.md)은 1.2.1.9용 과거 안내다.
- Python 검사는 `python -B -X utf8 -m unittest discover -s tests -p "test_*.py"`로 실행한다. 본체 빌드는 [빌드 안내](BUILD-BOOST.md)의 RC 8 절을 따르고 `python -B tests/check_universal_exports.py --rc8 <DLL>`로 확인한다. 본체 ZIP은 `startup.suite.package_nexus --rc8`, Full ZIP은 `startup.suite.options.package_full`이 고정 해시를 확인한 뒤 만든다.
- 게임 검증은 skyrim-devbench의 공용 잠금과 복구 절차를 따른다. MO2와 게임이 모두 종료된 상태에서 MO2 생성부터 로딩 화면 종료 및 SPS 입력 준비까지 재고 같은 세이브의 첫 로드도 따로 측정한다. 사용자가 PC를 쓰는 중에도 잴 수 있다. 시작이나 메뉴 시점의 배경 CPU가 2코어를 넘거나 컴파일러가 겹친 시간은 비교에 쓰지 않는다. 비교할 회차끼리는 해상도, 주사율, 원격 접속 여부를 맞춘다. 결과와 다음 회차 번호는 `verification/`의 해당 단계 문서와 작업일지에 갱신한다.
- 작업 저장소에서 공개 저장소로 직접 푸시하지 않는다. 공개할 때는 공개 저장소를 따로 받은 사본에 해당 파일만 옮겨 커밋한다. 태그와 릴리스는 사용자가 요청할 때만 만든다.
