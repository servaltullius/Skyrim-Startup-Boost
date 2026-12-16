# Skyrim 시작 시간 개선

- 최신 사용자 결정과 [작업일지의 현황](작업일지.md)을 먼저 확인한다. 설계 배경은 [인수인계](HANDOFF_PHASE2_ASTRA.md), 패키지 기준은 [베타 안내](startup/suite/docs/Beta1.md)와 [검증 기록](verification/suiteBeta1/RESULTS.md)에 있다. 과거 연구 구성과 배포 후보의 측정값을 구분한다.
- 넥서스판은 Data 루트에 통합 SKSE DLL과 INI를 둔다. 기존 모드와 MO2 파일을 교체하지 않는다. 개발 빌드와 패키지는 소스 밖의 별도 빌드 루트에 둔다.
- [개인 권장 구성](startup/suite/docs/Personal.md)은 본체에 USVFS 2P.1과 완료 알림 MO2를 모두 더한다. 루트 5개 파일은 백업·복구하며 넥서스 본체 ZIP에 섞지 않는다. [반복 실측](verification/suitePhase3/repeat.json)의 B17~B19가 1.2.1.9 전체 구성이다. [검증 기록](verification/suitePhase3/RESULTS.md)에서 KID 전수 검사와 원본 세이브 대조를 함께 확인한다.
- Python 검사는 `python -B -X utf8 -m unittest discover -s tests -p "test_*.py"`로 실행한다. [MSVC 빌드](startup/trace/build-msvc.ps1)에서 `-ActiveStartupSuite -TestStartupSuite`에 해당 실험 옵션을 붙인다. 베타 ZIP은 [검증기](startup/suite/package_suite.py)의 `--beta1 verify`로 확인한다.
- 게임 검증은 skyrim-devbench의 공용 잠금과 복구 절차를 따른다. MO2와 게임이 모두 종료된 상태에서 MO2 생성부터 로딩 화면 종료 및 SPS 입력 준비까지 재고 같은 세이브의 첫 로드도 따로 측정한다. 단계별 결과와 재시도 조건은 `verification/`의 해당 단계 문서에 갱신한다.
