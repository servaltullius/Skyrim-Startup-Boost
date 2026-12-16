# Optional USVFS 2A + ActiveStartupSuite v1.2.0 Beta 2 · 2026-12-16

**로컬 비교용 Go, 60초 목표와 공개 배포 No-Go.** [실측 ABBA](comparison.json)에서 원본 alpha.9와 Beta 2 본체 조합의 메뉴 평균은 89.009초, 2A와 같은 본체 조합은 83.393초였다. 평균 5.616초(6.31%) 줄었고 목표까지 23.393초 남았다. 첫 로드는 평균 0.2195초 늘었다. 소스 동봉·재빌드 및 기술적 패키지 검사는 통과했다. SSE-AT 정상 시작과 다른 환경의 호환성, 성능 효과의 재현성이 공개 판단의 제약이다.

## 같은 본체에서의 실측

ActiveStartupSuite-AE1170-v1.2.0-beta.2-9D0814117C.zip에서 직접 추출했다. [RC 영수증](../suiteBeta2/package.json)과 동일한 DLL A9C031FA…와 INI 49D232FD…를 매회 사용했다. Beta2.ini와 바이트가 동일하고 VerifyEnd=0이다. A는 설치 원본, B는 별도 2A 4종이다. 각 행은 MO2와 게임을 완전히 종료한 뒤 새로 시작했다. 배경 부하는 코어 수, 나머지 시간 단위는 초다. 단계별 수치는 표시 자릿수에서 반올림했다.

| 회차 | 배경 | MO2→게임 | 게임→입력 | 입력→데이터 | 데이터→메뉴 | 메뉴 합계 | Save120 첫 로드 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A1 | 0.75 | 17.630 | 19.628 | 27.777 | 27.607 | 92.642 | 18.422 |
| B1 | 1.01 | 16.070 | 17.322 | 25.633 | 24.109 | 83.134 | 19.140 |
| B2 | 1.20 | 16.529 | 16.762 | 26.074 | 24.287 | 83.652 | 17.837 |
| A2 | 0.65 | 15.843 | 18.147 | 26.315 | 25.071 | 85.376 | 18.116 |
| 원본 평균 | | 16.7365 | 18.8874 | 27.0460 | 26.3391 | **89.009** | 18.2690 |
| 2A 평균 | | 16.2995 | 17.0422 | 25.8535 | 24.1978 | **83.393** | 18.4885 |
| B−A | | −0.4370 | −1.8453 | −1.1925 | −2.1412 | **−5.616** | +0.2195 |

메뉴 합계는 MO2 생성부터 로딩 화면이 닫히고 SPS 입력이 가능한 메인 메뉴까지다. 중간 경계는 게임 프로세스 생성과 FasterCellLookup 로그의 kInputLoaded·kDataLoaded 시각이다. 첫 로드는 저널·관찰과 별도로 잰 값이다. 단순히 메뉴와 첫 로드를 더하면 107.278 → 101.8815초이며 두 동작 사이의 측정 준비 시간은 포함하지 않는다.

- B1−A1과 B2−A2의 메뉴 차이는 −9.508초와 −1.724초, 첫 로드는 +0.718초와 −0.279초다. MO2→게임은 −1.560초와 +0.686초로 방향이 달랐다. 원본 두 회 차이만 7.266초여서 5.616초를 고정 효과로 보기는 어렵다. [직전 Beta 2](../suiteBeta2/RESULTS.md)의 83.0095초는 다른 시점의 기록이다. 다음 검증은 동일 RC·세이브로 순서를 뒤집은 BAAB가 적합하다.
- 모든 회차에서 USVFS 로그의 버전·MO2 PID·게임 PID·초기화 성공과 최초 자식 트리 보고 계수 562,381을 확인했다. 드래곤스리치 Save120 로드 뒤 35초 동안 전투 0건, 적대 0명, 저널 열기·닫기 성공, qqq 무저장 종료, 새 크래시 0건이다. 인벤토리·퀘스트·MCM·SkyUI·플레이어·난이도 지문이 모두 기존 실내 기준과 같았다. 초기 검사에서 야외 suiteQueryRef1 기준 world_diff가 인벤토리와 플레이어 차이를 보고해 중단했다. 같은 Save120을 쓴 Beta 2 B1의 여섯 지문을 직접 대조하도록 수정한 뒤 보존한 A1을 재생했다.
- KID 5,786행 중 HighHeel은 순서대로 503·499·503·499건이었다. 각 회의 전체 분포와 색인은 기존 Beta 2의 Cold 또는 B1과 정확히 일치했다. [기존 필터 순서 실험](../stat/RESULTS.md)에서도 확인된 변동이다. 나머지 5,785행은 같았다. 전체 분포의 회차 간 일치 여부는 false로 보존했다. OAR 등록 내용, FCL 캐시 범위와 경고도 기준과 대조했다. 개별 레코드나 모든 모드 기능이 동일함을 입증하지는 않는다.

## 패치와 배포 단위

깨끗한 프로젝트 HEAD 429e10012d60465816bdc30f35d06171ade8c800에서 시작했다. 별도 [패치](../../startup/usvfsOptional2a/optional.patch)는 [Illustar0/usvfs 5f803d5](https://github.com/Illustar0/usvfs/tree/5f803d57295c6e485ca094e225b4bc03ab18d48a)의 버전 헤더와 directory_tree.h, tree_container.h에만 적용했다. 경로 삽입 커서와 절대 드라이브 경로 조회를 유지한다. 호출 내부 병렬 열거가 없고 usvfs.cpp는 원본과 같다. 원본 .gitattributes에 따라 헤더의 Git blob은 LF, 빌드 트리는 CRLF다.

[별도 ZIP](package.json)은 G:\skyrim-build\SkyrimStartup\dist_opt\USVFS-Optional-0.5.7.2-pr99-alpha.9-opt.2a-71B6983C3C.zip이다. manual의 네 파일은 MO2 루트 전용이고 모든 프로필과 자식 도구에 영향을 준다. [수동 설치·백업·복원 안내](../../startup/usvfsOptional2a/README.md), GPL-3.0-or-later 전문과 원본 고지, 수정자·날짜, 라이선스 고지, 실제 vcpkg copyright 134개, 수정 소스 303파일, 패치와 두 트리플릿, 빌드 스크립트, SHA256SUMS를 포함한다. SKSE 본체 ZIP과 분리했다. 동봉 소스를 새 빌드 루트로 풀어 [재빌드](rebuilt.json)하고 양쪽 PE 및 합성 컨트롤러 덤프를 대조했다. 의존성은 고정 레지스트리와 로컬 vcpkg 캐시를 사용했다. 완전 오프라인 빌드나 PE 바이트 재현은 검증하지 않았다.

[도구 집합](toolchain.json)은 VS 2022 Community v143 14.44.35207, cl 19.44.35221.0이다. 최초 빌드와 재빌드의 타깃별 vcpkg ABI와 Release 정적 라이브러리 11개씩의 SHA-256이 일치한다. [PE 검사](identity.json)는 설치본 네 해시, 기계 형식, 파일 버전, 링커 14.44, export 이름 및 ordinal을 고정한다. DLL은 x64·x86 각각 132개, 프록시는 각각 0개다. 일반·지연 CRT/STL import에서 추가 심볼은 네 파일 모두 0개다. DLL은 각각 5개와 4개가 줄었고 프록시는 동일했다. MSVCP140은 DLL 142개, 프록시 128개로 각각 유지됐다. OS 제공 UCRT는 설치본의 부분집합을 요구하고, VC 런타임은 14.44 x86·x64 및 x64 도구 두 곳의 실제 export로 대조했다.

## 오프라인 동등성과 공유 메모리

[실제 입력](offline.json)은 TKL - MUNG ADDON - SPS Test의 활성 모드 4,404개와 overwrite다. 이전 2B 당시와 비교하면 순환하는 nr_fg 로그 6개 이름만 바뀌었다. 이번 원본과 후보에는 같은 목록을 적용했다.

- 폴더 44,991개와 파일 281,787개를 326,778번 삽입했다. 고유 노드 280,818개이고 x64·x86 원본 및 후보 직렬화 4회의 SHA-256은 모두 70656f2e767b242910bc45369c9e1ce1b457a636e91a5790203ae884d86b779e다.
- 4,405개 루트를 각 아키텍처의 설치 DLL 1회와 후보 DLL 2회로 연결했다. 컨트롤러 순방향 덤프 6회 모두 43,183,576바이트, SHA-256은 1b896e6a39e6d26078dcf599b9d3545a511f1eef6d39cd31ed0e9681a68ed1fc다. 역방향 테이블 전체를 비교하지는 않았다.
- [실제 8.3 별칭](alias.json), 정션, 숨김 확장자, 대소문자 충돌, 빈 폴더, 부모 부재 즉시 오류와 생성 대상 플래그를 확인했다. [Edge](../../startup/usvfsOptional2a/Edge.cpp)는 같은 경로 삭제·재삽입, dir\*, 120단계 경로 및 아키텍처마다 동시 읽기 10,000회를 확인한다.

[웜 캐시 비교](growth.json)는 두 경로 최적화를 공통으로 유지하고 4배 할당 호출만 컴파일에서 제거한 순수 2배 대조군을 썼다. 정책별 예열 1회 제외 후 2배·혼합·혼합·2배 순서로 두 번 측정했다. 시간은 트리 구축 구간의 중앙값이다. 파일 열거, 덤프, x86 자식 조회는 제외했다.

| x64 정책 | 전체 트리 | 전체 확장 | 약 70 MiB | 최종 블록 | x86 조회 |
|---|---:|---:|---:|---:|---:|
| 순수 2배 | 2,387.709 ms | 6회 | 659.795 ms | 128 MiB | 160,768/160,768 |
| 혼합 | 2,358.713 ms | 4회 | 535.792 ms | 128 MiB | 160,768/160,768 |

혼합을 채택했다. 전체 중앙값 차이는 28.996 ms이고 매회 개선되지는 않았다. 경계 트리에서는 약 124 ms 줄고 최종 용량이 동일하다. [실제 공유 시험](../../startup/usvfsOptional2a/Boundary.cpp)은 x64 작성자를 살려 둔 채 별도 x86 프로세스가 최종 공유 블록을 열고 모든 목적지 문자열을 검사한다. x64 순방향 트리는 4 → 16 → 64 → 128 MiB, 선택적 할당 거부 시 2배, 64 MiB 이상과 x86 작성자는 항상 2배다. 전체 모드팩은 128 MiB를 넘어 두 정책 모두 최종 256 MiB였다. x86 자식도 생성자가 만든 블록 전체를 매핑한다. 주소 공간 단편화나 모든 모드팩의 성공을 보장하지 않는다.

## 외부 도구

[실행·복구 근거](smoke.json)는 MO2 바로가기에서 기동한 자식 PID, 실제 로드 모듈 경로와 SHA-256, USVFS 초기화와 종료 코드를 대조한다. 네 도구 모두 2A 초기화에 성공했고 누락 import나 진입점 오류를 관측하지 않았다. PG Patcher와 SSE-AT는 앱 폴더의 MSVCP140.dll 14.44.35211.0을 로드했다.

| 도구 | 결과 | 종료 코드 |
|---|---|---:|
| PG Patcher 2.5.0 | 런처에서 패치 전 Cancel. 원본 alpha.9도 동일 | -1 |
| SSE-AT 3.0.0 | 설정이 참조하는 Portable > Default 프로필 부재. 원본 alpha.9도 같은 InstanceNotFoundError. 정상 시작 미확인 | 1 |
| SSEEdit 4.1.5f x86 | x86 프록시 성공, 가상 플러그인 목록 표시, 모듈 선택 창 닫기 | 0 |
| SSEEdit 4.1.5f x64 | 가상 플러그인 목록 표시, 모듈 선택 창 닫기 | 0 |

두 편집기에서 ccasvsse001-almsivi.esm과 ccbgssse001-fish.esm 등을 화면으로 확인했다. 양쪽 예외 로그에 8001010D가 1건씩 추가됐다. x64 추가분에 UiaRaiseAutomationEvent가 있다. 이전 2B에서도 같은 코드가 있었고 원인을 특정하지 않았다. 사용자 프로필 생성이나 설정 수정, 패치·번역·플러그인 로드·저장 시험은 하지 않았다. 도구 시험은 같은 잠금 안에서 각 도구와 MO2를 완전히 종료한 뒤 다음 도구를 시작했다. 개인 설정과 기존 예외 로그를 포함한 도구 3개 폴더 전체를 사전 백업해 복원했다.

## 원복과 재생

도구 시험 1세션과 A1·B1·B2·A2 각각에서 mo2-lock.ps1로 독립 잠금을 잡았다. 세션마다 원본 4종의 해시와 사본을 확인하고 변경 전 등록했다. 도구 대조는 한 잠금 안에서 원본으로 복귀했다. 게임은 매회 MO2·게임·프록시가 모두 종료된 상태에서 시작했다. 45 GiB 이상 커밋 여유와 배경 CPU 2코어 이하를 확인했다. SKSE DLL과 INI는 매회 휴지통으로 회수하고 원본 4종, MO2 설정과 시각, SimpleIME, D3D·폰트 캐시를 대조했다. 양쪽 CellOffsets 2,428개·1,785개, 세이브 355개와 스크린샷 288개도 확인했다.

[확장 감사](audit.json)는 각 세션의 원복 전 자연 변동 파일을 하나씩 기록한다. 게임 1회당 mods 53개, overwrite 35개(교체된 로그의 이전·새 경로 포함), 시험 프로필 6개, MO2 logs 5개다. 도구 세션은 시험 프로필 6개, MO2 logs 15개, SSEEdit 3개, SSE-AT 3개, 로컬 설정 1개다. before와 after의 단위는 바이트와 UTC mtime ns이며 null은 파일 부재다. 공개 자료에서는 파일명과 상대 경로 해시로 식별한다. 비공개 before.gz, natural.json, restored.json은 .local/opt2a{Smoke,A1,B1,B2,A2}에 있다. mods 전체·overwrite 전체·시험 프로필 전체 외에 MO2 logs와 로컬 Skyrim Special Edition 설정, Smoke에서는 도구 3개 폴더 전체까지 검사한다. 게임 회차마다 382,737개 중 변동 가능성이 높은 3,265개, 도구 시험은 395,347개 중 15,875개를 사전 복사하고 내용까지 검사했다. 순환 교체된 nr_fg 원본, 도구 설정과 예외 로그, MO2가 갱신한 로그·설정은 사전 사본으로 복원했다. 새 로그는 보관하고 휴지통으로 회수했다. 감사 대상에 남은 추가·누락·변동은 0개다. 나머지 파일에 대한 동일 크기·동일 시각의 내용 변경이나 이 범위 밖의 통상적인 게임·SKSE 로그 갱신까지 배제하지는 않는다.

실행 원자료는 .local/opt2a{A1,B1,B2,A2}/B1 아래에 있다. 내부 B1은 매회 동일한 Beta 2 본체를 배치하는 단일 실행 슬롯이다. USVFS 원본 로그 4개, ActiveStartupSuite·LoadAccel·Modex·KID·OAR·FasterCellLookup·skse64 로그 28개와 도착 시각, 단계 마커, 저널·관찰·종료·복구 자료를 보관했다. skse64.log 사본은 DPAPI CurrentUser 암호문이다. 재생에는 같은 Windows 사용자와 기존 suiteQueryRef1·2, suiteH1IndoorRef 기준 자료가 필요하다. 도구 실행 자료는 .local/opt2aSmoke, 전용 실험 스크립트와 빌드·PDB·덤프는 G:\skyrim-build\SkyrimStartup\usvfsOptional2a에 있다.

### 회귀 결과

Python 기존 704개와 신규 7개가 모두 통과했다. 처음에는 시험 임시 폴더의 길이 때문에 설치기의 200자 캐시 경로 검사에서 11건이 실패했다. 원래 검사와 테스트는 유지하고 임시 폴더만 G:\skyrim-build\SkyrimStartup\u2a로 줄여 711개를 다시 실행했다. 테스트 임시 파일과 복구가 확인된 미변경 중복 사본은 PowerShell 휴지통 방식으로 회수했다. 변경 파일과 재생에 필요한 사본은 보관했다.

1.1.0, Beta 1, Beta 2, 2B의 시작 전후 전체 ZIP SHA-256은 각각 동일했다. 기존 네 ZIP과 신규 ZIP의 verify, Beta 2·2B와 2A의 로그 재생을 통과했다. 2A의 실행별 live.json과 comparison.json 재생 결과는 바이트까지 일치했다. 도구 세션 중 새 회귀 테스트 파일을 추가해 해당 세션의 Git 상태 비교만 달랐다. 보호한 프로젝트 경로와 기존 본체 소스·INI에는 변경이 없다. 커밋·푸시·게시하지 않았다.

### 재검증 명령

~~~powershell
$w='G:\skyrim-build\SkyrimStartup\usvfsOptional2a'
$v='verification/usvfsOptional2a'
python -B -X utf8 -m startup.usvfsOptional2a.package verify "$w\..\dist_opt\USVFS-Optional-0.5.7.2-pr99-alpha.9-opt.2a-71B6983C3C.zip"
python -B -X utf8 -m startup.usvfsOptional2a.rebuild_check $w "$w\rebuilt"
python -B -X utf8 -m startup.usvfsOptional2a.smoke
python -B -X utf8 -m startup.usvfsOptional2a.audit
python -B -X utf8 -m startup.usvfsOptional2a.compare --replay
python -B -X utf8 startup/suite/package_suite.py verify
python -B -X utf8 startup/suite/package_suite.py --beta1 verify
python -B -X utf8 startup/suite/package_suite.py --beta2 verify
python -B -X utf8 -m startup.usvfsOptional.package verify "$w\..\dist_opt\USVFS-Optional-0.5.7.2-pr99-alpha.9-opt.2b-23C5F492D2.zip"
python -B -X utf8 -m unittest discover -s tests -p "test_*.py"
~~~

오프라인 재측정은 별도 빈 경로에 [build.ps1](../../startup/usvfsOptional2a/build.ps1)의 -Root와 -QA를 지정한다. installed에 원본 4종을 준비하고 [inventory.py](../../startup/mo2/inventory.py)로 manifest.tsv와 표준 출력 input.json을 새로 얻는다. fixture/a/link는 같은 루트의 fixture/target을 가리키는 정션이다. 기존 startup.usvfsOptional.offline 및 alias를 새 루트에 실행하고, 새 결과 폴더에 offline.json을 두고 startup.usvfsOptional2a.growth에 빌드 루트와 그 결과 폴더를 전달한다. 보존된 2B 빌드의 소스 줄바꿈 경고는 2B verify에서만 발생했다. 2A의 Git diff는 경고 없이 패치와 일치했다.
