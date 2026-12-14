# LoadAccel 대형 참조 검색 실험

[실게임 결과](../../verification/data/RESULTS.md)에서 대형 참조 검사 비용은 줄었지만 시작 시간 단축은 확인되지 않았다. 이 코드는 Steam 1.6.1170 로컬 실험용이다. 기본 모드팩과 3차 통합판에는 포함하지 않았다.

## 변경 범위

[LoadAccel 0.3.3 원본](https://github.com/kkw1010-dev/LoadAccel/tree/1f3995cc99cb327a91ea48c312741348bbd08052)의 `LargeRefCore.h`에서 검색 함수 `Occurs`만 바꾼다. 이 함수는 인덱스가 “없음”으로 판정한 참조 중 정해진 표본을 다시 대조한다. 원본의 검사 주기, 순회 순서, 인덱스 관리, 엔진 호출과 게임 데이터 로드 종료 후 정책은 유지한다.

- [VerifiedSearch.h](VerifiedSearch.h)는 각 셀의 현재 목록을 읽고 32비트 FormID를 한 번에 최대 16개 비교한다. 마지막 묶음은 유효한 칸만 읽고 비교한다. 빈 칸에 남은 값이나 영역 밖 데이터를 일치로 세지 않는다. 호출 사이에 게임 포인터나 결과를 보관하지 않는다.
- CPU와 운영체제의 AVX-512F 지원을 모두 확인한다. 지원하지 않는 환경에서는 원본 검색을 쓴다. 실제 게임 검증은 AVX-512F 지원 환경에서만 했다.
- [prepare.py](prepare.py)는 고정한 Git 리비전에서 원본을 읽어 별도 빌드 폴더에 소스를 만든다. 검증용 검색 속도로 원래 엔진의 소요 시간을 추산할 수 없어서 해당 추정치만 로그에서 뺐다. 실행 모드는 LoadAccel.log의 `VerifiedSearch v1`에 기록한다.
- `-Audit` 빌드는 검색할 때마다 두 경로를 대조하고 원본 결과를 반환한다. 통계는 kDataLoaded 시점의 `VerifiedSearch audit` 행에 남긴다. 속도 비교에는 이 빌드를 사용하지 않는다.

## 재현

1. 프로젝트 루트의 `.local/LoadAccel`에 위 원본 저장소와 해당 커밋이 있어야 한다. x64 MSVC 개발자 PowerShell에서 [test.ps1](test.ps1)을 실행하면 기존 두 테스트와 [경계·무작위 비교](search_test.cpp)를 수행한다. 게임과 MO2에 접근하지 않는다.
2. [build.ps1](build.ps1)은 기존 [계측기 빌드](../trace/build-msvc.ps1)와 같은 CommonLibSSE-NG 정적 라이브러리와 네 가지 경로 인자를 사용한다. 로컬 CommonLib 체크아웃은 `8ffc2b74af015f837de53cc02b0cb470a15678e4`였다. DLL은 `.local/loadOut`에 생성한다. 실제 회수한 속도판과 검증판은 `.local/dataTrial`에 별도로 보관했다.
3. 기록이 남아 있는 이 작업 폴더에서 `python -X utf8 startup/data/compare.py`로 [비교 결과](../../verification/data/comparison.json)를 재생성한다. 기존 통합판 검증 데이터, 여섯 실행의 로그, 회수한 두 DLL, 시스템 CPU 표본이 필요하다. `second-pair.csv`는 두 번째 쌍과 별도 검증 실행에서만 수집한 스레드 표본이다. 속도 비교용 네 실행과 별도 검증을 구분한다.
4. `python -X utf8 -m unittest discover -s tests -p "test_*.py" -q`로 집계 및 실패 판정 테스트를 실행한다.

수정한 LoadAccel 코드의 라이선스는 원본과 같은 GPL-3.0-or-later다. [원본 라이선스](https://github.com/kkw1010-dev/LoadAccel/blob/1f3995cc99cb327a91ea48c312741348bbd08052/LICENSE)를 참고한다. 이 실험의 DLL은 외부 배포용으로 준비하지 않았다.
