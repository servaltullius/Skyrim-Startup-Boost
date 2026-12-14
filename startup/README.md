# 모드팩 시작 시간 측정과 KID 시험판

**[126차 개인용 구성](../verification/catalogOnly/RESULTS.md)은 원래 팩 평균 145.600초에서 일반 실행 평균 45.866초로 99.734초(68.50%) 줄였습니다.** 원본 두 번의 편차가 컸습니다. 둘 중 빠른 137.507초와 비교하면 평균 91.640초 단축입니다. 시험판 첫 실행은 52.244초, 세 번째부터 잰 세 번의 최단은 45.739초입니다. 전체 최단은 [123차](../verification/resourcework/RESULTS.md)의 45.541초입니다.

[실행 및 오류 검사](resourcework/guarded.py) · [캐시 입력 확인](shareddirs/key_parts.py) · [압축 파일 생성](kit/resources.py) · [설치 복원 시험](kit/rehearse.py) · [작업일지](../작업일지.md)

**125차에서 게임 실행 전 MO2가 비정상 종료됐습니다.** Windows가 힙 손상 오류를 기록했습니다. [사건 기록](../verification/fullResourceIncident/RESULTS.md)을 확인하세요. 원인은 미확정이며, 121차 개인용 ZIP의 추가 기능인 StartupMetadata는 재검증 전까지 사용을 보류합니다. 122차 공통판에는 이 추가 기능이 없습니다. 125차 배포 파일은 만들지 않았습니다.

이 폴더는 SkyrimFastCRC와 독립적이다. 측정에는 FastCRC를 넣지 않았다.

## 최근 모드팩 시험

[123차 교차 비교](../verification/resourcework/RESULTS.md)에서 121차 구성 평균 47.365초에 두 모드 변경을 더해 평균 46.007초와 최단 45.541초를 측정했다. [소스 확인](resourcework/provenance.py) · [변경](resourcework/transform.py) · [실행 검증](resourcework/verify.py)

[122차 공통 구성](../verification/commonLayer/RESULTS.md)에서 원래 팩 평균 138.187초, 기본 109.954초, 확장 102.653초를 측정했다. [공통 파일 선택](commonpack/prepare.py) · [실행 검증](commonpack/verify.py) · [패키지 제작](kit/common.py) · [복원 시험](kit/rehearse_common.py)

[121차 직접 비교](../verification/completeProgress/RESULTS.md)에서 원본 평균 138.127초, 시험판 첫 실행 53.487초, 일반 평균 46.290초와 최단 45.963초를 측정했다. [실행 검증](progress/direct.py) · [개인용 파일 생성](kit/progress.py) · [툴챈 초안](post/progress.py) · [작업일지](../작업일지.md)

[113차 직접 비교](../verification/catalogReady/RESULTS.md)에서 원본 평균 138.072초, 첫 사용 50.595초, 일반 3회 평균 47.816초와 최단 47.382초를 측정했다. [111차의 세 변경](../verification/jointtables/RESULTS.md)을 사용하며 [폴더 조사 공유](shareddirs/auto.py)를 두 번 독립 검사 후 켠다. [시험판 생성기](kit/joint_tables.py) · [검증 코드](jointtables/direct.py) · [작업일지](../작업일지.md)

### 앞선 비교

[97차 직접 비교](../verification/referencePages/RESULTS.md)에서 기존 모드팩 평균 138.399초, 시험판 첫 실행 52.718초, 일반 실행 3회 평균 48.221초를 기록했다. [95차 폼 조회 비교](../verification/formPages/RESULTS.md)의 단일 최단은 47.426초다. 두 프로그램 종료 후 MO2 실행부터 메인 메뉴 입력 준비까지 측정했다. [개인용 설치 주의사항](../dist/README.md)과 [복사용 본문](../dist/SkyrimStartup-97-body.txt), [작업일지](../작업일지.md)를 함께 확인한다.

[90차 직접 비교](../verification/referenceBranches/RESULTS.md)에서는 원래 구성 평균 137.386초, 시험판 첫 실행 52.938초, 이후 목록을 재사용한 세 번의 평균 48.829초였다. [89차 폴더 검사 변경](../verification/physicalBranches/RESULTS.md)과 별개로, 두 번째 CPU 진단에서 Forms가 원래 조회로 돌아가 58.334초가 걸린 사례도 기록했다. [설치 전 주의사항](../dist/README.md)과 [복사용 본문](../dist/SkyrimStartup-90-body.txt)을 함께 남겼다.

[작업일지](../작업일지.md)에서 주요 변경과 중단 기록을 확인한다. [86차 직접 대조](../verification/referenceCompiled/RESULTS.md)에서는 원래 구성 평균 139.826초, 85차 시험판의 반복 평균 50.209초였다. [툴챈 미리보기](../dist/SkyrimStartup-86-preview.html)와 [본문](../dist/SkyrimStartup-86-body.txt)을 함께 남겼다.

[78차 원래 구성과 직접 비교](../verification/referenceLatest/RESULTS.md)에서는 활성 모드 4,404개를 유지한 상태로 MO2 실행부터 조작 준비까지 평균 136.726초에서 49.795초로 줄었다. 첫 실행은 55.834초였다. [툴챈 미리보기](../dist/SkyrimStartup-78-preview.html)와 [복사용 본문](../dist/SkyrimStartup-78-body.txt)은 이 직접 비교를 기준으로 작성했다.

[76차 대조 및 반복 결과](../verification/unified/RESULTS.md)와 [개인용 시험판 안내](../dist/README.md)를 확인한다. 69차 및 그 이전의 Forms 0.1.0이 포함된 패키지는 [시작 중 종료 오류](../verification/unified/INCIDENT.md)를 확인해 사용을 보류했다. 아래 KID 단독 시험 절차는 첫 시험용 문서다. 통합판은 MO2 공용 파일도 사용한다.

- 70~71차에서 [로더 물리 코어 분리](../verification/coreSets/RESULTS.md)와 [문자열 색인 축소](../verification/stringpool/RESULTS.md)를 비교하고 기본판에서 제외했다.
- 72~73차는 [MO2 설정 파일 병렬 읽기](../verification/metadataRead/RESULTS.md)와 [경로 작업 메모리 재사용](../verification/pathStorage/RESULTS.md)을 분리해 측정했다. 76차에서 함께 켜고 동일한 디스크 입력과 게임 초기화 결과를 검증했다.
- 74~75차는 [물리 폴더 부재와 가상 폴더 상태](../verification/rootEvidence/RESULTS.md), [글꼴 윤곽선의 경로 수 계산](../verification/outlines/RESULTS.md)를 확인하고 기본판에서 제외했다.
- 76차는 MO2가 만들어진 시각부터 로딩 화면 종료와 SPS 입력 준비 중 늦은 쪽까지 계산한다. 두 프로그램은 매번 종료하며, 일반 Windows 파일 캐시는 유지한다. 목록 생성과 반복 실행을 분리한다. 세이브 진입 시간과 메뉴 이후 화면 조작 검사는 시작 시간에 더하지 않는다.
- 77차는 [물리 폴더의 응답을 먼저 확인](../verification/rawEvidence/RESULTS.md)하고 전체 133,359건 중 35건만 대상이 돼 채택하지 않았다.

- 79차 [가상 경로 분류](../verification/exclusions/RESULTS.md)에서는 폴더 검사를 생략하는 변경을 보류했다.
- 80차 [메모리 재사용 시험](../verification/reusePilot/RESULTS.md) 중 Forms가 원래 처리로 돌아간 사례를 확인했다. 이 세트는 비교에서 제외했다.
- 81차 [SKSE 초기화 시간](../verification/skseStart/RESULTS.md)에서 6회 평균 5.485초 중 DLL 목록 확인은 0.103초였다.

- 82차 [연결 상태와 메모리 재사용](../verification/reuseLocal/RESULTS.md)에서 선택 기능 두 가지를 8회 확인했다. 재사용을 켠 세 번은 평균 49.561초, 최단 48.722초였다.
- 83차 [MO2 폴더 읽기 겹치기](../verification/earlyInventory/RESULTS.md)에서 게임 생성까지 평균 0.261초 단축됐지만 전체 중앙값은 늘어 보류했다.
- 84차 [실제 모드팩 실행 경로를 사용한 컴파일](../verification/compilerTraining/RESULTS.md)에서 모듈 5개를 빌드했다. [수집 중 제외한 시험 두 건](../verification/compilerTraining/INCIDENT.md)도 별도로 기록했다.

- 85차 [기동 기록을 적용한 빌드](../verification/compilerLocal/RESULTS.md)에서 같은 세션의 기존 최적화판과 비교해 3회 평균 51.923초가 50.708초로 줄었다.

## 적용 범위

- Skyrim SE Steam 1.6.1170, SKSE 2.2.8, Address Library, Keyword Item Distributor 3.4.0.1 AE와 `TKL - MUNG ADDON - SPS Test`에서 시험했다.
- [powerofthree의 KID 3.4.0](https://github.com/powerof3/Keyword-Item-Distributor/tree/v3.4.0) 기반의 비공식 실험 빌드다. KID가 정한 순서를 받아 레코드별로 검사할 규칙을 추린다. 통과 여부, 확률, 제외 조건, 특성, 키워드 추가 및 배포 완료 이벤트는 기존 코드가 맡는다.
- 짧은 문자열 여러 개를 한 번에 검색하는 Aho–Corasick 알고리즘과 비트 집합을 사용한다. 아이템에 새 키워드를 붙일 때마다 뒤쪽 후보를 추가한다. 연관 마법 효과나 특수 필터를 배제할 수 없으면 원래 판정을 실행한다. 분류별 스레드 수와 마법 효과 선처리는 유지했다.
- 실행 간 판정 결과를 저장하지 않는다. 기존 INI와 ESP, 게임 실행 파일, MO2, USVFS를 수정하지 않는다. 다른 KID 버전용으로 쓰면 새 문법과 동작이 달라질 수 있다.
- 테스트를 끝낸 뒤 일상용 프로필에 상시 적용하지 않는다. 설치 여부는 `verification/startup/RESULTS.md`의 검증 결과로 판단한다.

## 시험 방법

1. 원본 KID 모드를 유지한다. 별도 시험 프로필에만 ZIP을 새 모드로 설치하고 왼쪽 목록에서 원본 KID보다 아래에 둔다. `SKSE/Plugins/po3_KeywordItemDistributor.dll` 하나만 최종 승자여야 한다. 파일명 변경이나 두 DLL 동시 로드는 피한다.
2. 원본 KID와 같은 로그 `Documents/My Games/Skyrim Special Edition/SKSE/po3_KeywordItemDistributor.log`에서 `Startup index v0.1.0 audit=false`와 `Distribution took`을 확인한다. 모드를 끄면 원본으로 되돌아간다.
3. 검증용으로만 DLL 옆에 빈 파일 `KID-Startup.audit`를 두면 레코드마다 동일한 입력으로 원래 루프와 인덱스를 각각 실행한다. 통과한 규칙 번호와 순서를 비교하고 다르면 그 레코드에는 원래 결과를 사용한다. 비교 뒤 실제 반영은 한 번이다. `audit=true`에서만 `mismatches`에 의미가 있다. 검증 모드는 속도 비교에서 제외한다.
4. 원본과 다른 키워드 집계나 게임 동작이 나타나면 시험 모드를 끄고, 두 로그와 배포 순서를 보존한다. 세이브 파일을 새로 덮어쓰지 않고도 메뉴까지 검사할 수 있다.

## 재현

- Visual Studio 2026 x64 Developer PowerShell, Windows SDK 10.0.26100.0, Ninja, CMake, Python 3.13과 Git, vcpkg를 사용했다. vcpkg의 시험 커밋은 `6d7bf7ef2193e2d1c5798a5ff8811d533104c861`이다. KID와 해당 CommonLibSSE 서브모듈은 `kid/prepare.py`에서 커밋을 확인한다. fmt 12용 const 보정과 UNICODE 정의가 포함된다.
- 작업 폴더에서 `./startup/kid/build.ps1`로 로컬 빌드한다. 빌드 스크립트는 게임 폴더에 설치하지 않는다. `.local/kid`는 패치 전용 체크아웃이다. `.local/kidVS`에 컴파일 결과를 쓴다. 재빌드로 바이너리 해시가 바뀌면 새 검증이 필요하다.
- `cl /nologo /std:c++latest /EHsc /O2 tests\StartupPatterns.cpp /Fo.local\Patterns.obj /Fe.local\Patterns.exe` 실행 뒤 `.local\Patterns.exe`를 실행한다. `python tests/test_startup.py`로 시간 경계, 중복 실행, 구성과 배포 결과 차이 검출을 점검한다.
- 로그 원본은 개인 로컬 경로 `.local/startup01/<회차>`에 있다. `session.json`에는 실제 MO2와 게임 PID, 시간대 포함 프로세스 생성 시각, 목록과 바이너리 해시가 있다. 메뉴와 시험 세이브 확인은 각 PID의 `menu.json`, `save.json`에 분리했다. MO2가 종료되고 Root Builder 정리가 완료된 뒤 `mo_interface.log`, PID가 맞는 `usvfs.log`, SKSE 로그를 함께 보관했다.
- `python startup/profile_start.py .local/startup01/stock1 -o verification/startup/stock1.json`으로 한 회차를 분석한다. MO2 로그의 UTC와 SKSE의 로컬 시간, 두 가지 밀리초 표기와 자정 경계를 처리한다. `python startup/cpu_sample.py .local/system.csv --seconds 180`은 전체 CPU 사용률을 1초 간격으로 기록한다. 회차 폴더의 바로 위에서 `system.csv`를 찾고 시각이 겹치는 표본만 보고한다.
- `python startup/kid/compare.py`와 `python startup/kid/package.py`는 검증 기록을 읽는다. ZIP은 원본의 파일명을 유지하며 라이선스 고지를 포함한다. 공개 배포나 게시를 수행하지 않는다.

## 측정 해석

- 실행 기준은 닫힌 MO2를 명시적으로 프로필과 함께 실행한 시점이다. 윈도우 파일 캐시를 지우거나 PC를 재부팅하지 않았다. MO2가 이미 열린 상태에서 실행 버튼을 누르는 경우는 별도 측정이 필요하다.
- 끝 시점은 Type Mode의 Main Menu 열림 이벤트다. Loading Menu 닫힘 시각과 DevBench 메뉴 목록, 팝업 유무를 따로 확인한다. DevBench의 키보드 준비가 false여서 실물 키 입력 시각을 의미하지 않는다.
- 데이터 로드 경계는 FasterCellLookup이 수신한 kDataLoaded 시각이다. SKSE 콜백은 순차적으로 실행될 수 있어 그 시각에 모든 모드가 초기화를 끝낸 것은 아니다. KID, OAR, SkyPatcher 등 하위 타이머를 총시간에 다시 더하지 않는다.
- 세이브 구간은 동일한 TN_autotest_base에서 kPreLoadGame부터 kPostLoadGame까지다. 별도로 playerLoaded, 메뉴 상태를 확인한다. 메인 메뉴에 머문 시간은 세이브 구간에서 빠진다.
- [Faster USVFS alpha.9 소스](https://github.com/Illustar0/usvfs/blob/5f803d57295c6e485ca094e225b4bc03ab18d48a/src/usvfs_dll/hookcontext.cpp#L59-L68)는 정방향 트리를 4 MiB로 시작한다. 이 프로필의 정방향 트리는 256 MiB까지 늘어났다. 크기 조정 비용만 따로 측정하지 못했다. Root Builder 매핑 완료 후 게임 생성까지의 값은 그 사이에 수행된 모든 작업을 포함한다.
