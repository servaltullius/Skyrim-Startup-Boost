# Optional MO2 USVFS 2B 시험 · 2026-12-16

**60초·공개 배포·전체 원상복구 판정은 No-Go.** [실게임 6회](comparison.json) 중 야외 ABBA에서 평균 90.116초에서 80.592초로 줄었다. 두 쌍 모두 개선됐으나 첫 쌍이 평균 차이 대부분을 차지했다. 60초까지 20.592초 남았다. 4종 빌드·export·독립 트리·실도구의 가상 모듈 확인·실게임·재생·패키지 검증을 마쳤다. 기존 nr_fg 로그 6개는 삭제 후 복구되지 않았다. 도구 설정과 일부 파일의 실행 전 내용도 확인할 수 없다.

## 대상과 구현

기준 저장소는 `8426cb09f142132c18b66346f8c9b6f34fff1c1a`이다. 넥서스 본체는 Data 루트용 단일 SKSE DLL과 INI로 유지한다. 이 실험의 4개 파일은 별도 수동 설치용이고 MO2 인스턴스 전체에 영향을 준다. Beta 1, 1.1.0 및 기존 배포 INI에는 포함하지 않았다.

[원본](https://github.com/Illustar0/usvfs/tree/5f803d57295c6e485ca094e225b4bc03ab18d48a)은 `v0.5.7.2-pr99-alpha.9`이고 [패치](../../startup/usvfsOptional/optional.patch)는 버전 헤더, tree_container.h, directory_tree.h, usvfs.cpp 네 파일만 바꾼다. [4개 파일별 검사](identity.json)에서 x64와 x86 DLL이 각각 132개, 두 프록시가 각각 0개다. 설치본의 SHA-256을 고정하고 PE 기계 형식, DLL 여부, 파일 버전, 모든 export 이름과 ordinal을 대조했다. 버전은 네 파일 모두 `0.5.7.2-pr99-alpha.9-opt.2b`다.

[원본·후보 해시](identity.json)와 일치하는 4종을 PE로 대조했다. 링커 버전은 원본 14.44, 후보 14.50이다. `MSVCP140.dll` import 수는 x64·x86 DLL 각각 142개에서 169개로 늘었고 두 프록시는 각각 128개로 같았다. `TOOLS\PG Patcher`와 `TOOLS\SSE-AT`에는 앱 로컬 런타임 14.44.35211.0이 있다. 두 도구는 실행 검증하지 않았으며 import 수만으로 호환성 여부를 판정할 수 없다. 다음 2A는 v143(14.44) 도구 집합으로 4종을 빌드하고 아키텍처별 import 심벌을 원본 및 앱 로컬 런타임의 export와 대조해야 한다.

- tkl.1의 경로 삽입 커서는 성분 뷰를 보관하고 한 번만 전진한다. tkl.2의 조회는 절대 드라이브 경로만 한 번 변환하며 그 외 경로에는 Boost 순회를 유지한다.
- 고정 256 MiB 선할당을 이식하지 않았다. 순방향은 4 MiB로 시작한다. x64에서 4~64 MiB의 블록이 가득 차면 4배를 먼저 시도하고 생성이 거부되면 기존 2배 경로를 쓴다. x86은 원래대로 2배다. 전체 입력에서 x64 확장은 6회에서 3회로 줄었고 x86은 6회였다. 최종 크기는 모두 256 MiB였다.
- [README](../../startup/usvfsOptional/README.md)의 x86 2배 확장은 x86이 직접 확장할 때만 해당한다. x64가 64 → 256 MiB로 늘린 공유 블록은 x86 자식도 256 MiB로 매핑해야 한다. 64 MiB를 초과하고 128 MiB 안에 들어가는 트리는 원래 128 MiB로 충분해도 후보는 256 MiB의 연속 가상 주소 공간이 필요할 수 있다. 이 64~128 MiB 구간의 x86 매핑은 미검증이며 2A에서도 확인해야 한다.
- `ParallelUSVFS`의 a9296aa는 usvfs.cpp 1822~1835행에서 대기열이 비었을 때만 부모를 검사하고 연결을 보류한 채 TRUE를 반환한다. 합성 시험은 첫 연결 성공 직후 부모가 없는 두 번째 목적지를 준다. 설치본은 두 아키텍처에서 FALSE와 ERROR_PATH_NOT_FOUND를 즉시 반환한다. 지연 큐에 두 번째 요청까지 넣고 성공을 반환하면 이 계약을 위반한다. 반환 뒤 원본이 바뀌는 경우에도 과거의 정적 매핑을 뒤늦게 복원할 수 없다. 과거 119-export 바이너리는 사용하지 않았다.
- 따라서 이번 2B는 **호출 내부로만 지연 범위를 제한**했다. 일반 재귀 플래그만 있고 재분석 지점이 아닌 형제 디렉터리가 8개 이상이면 최대 3개 열거를 병렬로 시작한다. 트리 수정은 원래 깊이 우선 순서에서 단일 작성자만 수행하며 다음 API 호출로 넘기지 않는다. 재분석 지점은 미리 읽지 않고 원래 경로로 순회한다. 작업 생성이나 결과 회수 실패 시 동기 열거를 쓴다. 원본과 마찬가지로 열거 도중 외부 변경의 완전한 스냅샷 격리는 보장하지 않는다. MO2 2.5.2 전용 코드, FastFind, EarlyViews, StartupCatalog는 사용하지 않았다.
- alpha.9의 `src/thooklib/hooklib.cpp` 385행 이하 HookDisasm은 UD_OP_JIMM 전반을 거부하지 않는다. 같은 계보의 `ttrampolinepool.cpp` 404~429행에는 x64 조건 분기 지원 제한이 기록되어 있다. 이번 변경은 thooklib를 그대로 유지했다. 실제 도구와 게임에서 초기화가 성공한 범위 밖의 함수와 운영체제에 대해 안전성을 보증하지 않는다.

## 트리와 도구

[오프라인 원자료](offline.json)는 SPS Test 프로필의 활성 모드 4,404개와 overwrite를 순서대로 읽었다. 폴더 44,991건, 파일 281,787건이며 전체 326,778회 삽입 뒤 독립 노드는 280,818개다. 이름·목적지·플래그·자식 수를 직렬화한 x86/x64 원본 및 후보 4회가 모두 `3b1672b85f871ebfd31f0467c36b49bf2b9849c940e7a6e25ba3a0f59e0334d4`다. 원본의 재귀 보고 계수는 561,635이고 독립 노드 수와 다르다.

설치 DLL과 후보의 실제 컨트롤러 API로도 4,405개 루트를 연결했다. 설치본 각 1회, 후보 각 2회의 43,183,576바이트 순방향 덤프 SHA-256이 모두 `47d0c2b26fd277f3a876f50f40b408e979448fdc9dc9dde1a4951b911d461285`다. API 덤프에는 원본 직렬화에 없는 플래그가 추가되지 않으므로 두 검사를 함께 본다. 이 결과는 독립 재생의 순방향 트리에 대한 것이다. 실행 중인 MO2의 역방향 테이블까지 바이트 단위로 측정하지는 않았다.

합성 입력에는 대소문자 충돌과 덮어쓰기, 빈 폴더, 숨긴 확장자, 정션, 부모 부재 오류와 생성 대상 플래그를 포함했다. Edge는 삭제·재삽입 동작, 와일드카드, 120단계 경로와 4개 동시 읽기 작업에서 아키텍처별 10,000회 원본 조회를 대조한다. [실제 8.3 별칭](alias.json)과 긴 경로를 섞은 매핑도 네 덤프가 같다.

[실제 도구](smoke.json)는 MO2 등록 SSEEdit 4.1.5f x86과 SSEEdit 4.1.5f x64다. 두 Module Selection 화면에서 실제 Data 폴더에 없는 Creation Club Files 제공 플러그인 세 개를 확인했다. x86 프록시 성공과 각 프로세스의 후보 초기화 로그를 확인하고 모듈 로드 전에 취소했다. 편집·저장이나 전체 플러그인 로드 시험은 하지 않았다. 두 도구 모두 정상 종료했고 새 크래시 덤프는 없었다. [smoke.json](smoke.json)의 `exception_codes`에는 양쪽 모두 `8001010D` 하나만 있고 `uia_event`는 x64에서만 참이다. `Exception: nil!`은 JSON에 수록되지 않은 원문이다. 보관한 `.local/opt2bSmoke/held/`의 SSEEditException.log와 SSEEdit64Exception.log에서 각 backup 사본 이후에 추가된 UTF-16LE 구간을 대조해 양쪽에서 확인했다. 원본 환경에서도 같은 코드의 과거 기록이 있다. 이번 예외의 원인이 USVFS인지는 확인되지 않았다.

도구 출력 폴더는 실행 이후 갱신된 파일이 없었다. MO2가 다시 쓴 plugins.txt는 주석 외 4,210행이 같았고 시험 전 SHA-256과 일치하는 보관본을 복구했다. SSEEdit_log.txt와 64비트 예외 로그는 백업으로 돌렸다. 32비트 예외 로그는 시험 전 기록한 8,599,032바이트 경계와 새 세션 시각으로 추가분을 분리했다. 사전 해시와 원래 수정 시각은 미확인이다. 사용자 로컬 설정 Plugins.sseviewsettings는 도구가 다시 썼고 DeveloperMessage.LastShownOn이 시험일이다. 사전 백업을 확보하지 못해 이전 내용을 추측하여 덮어쓰지 않았다. 따라서 **외부 도구 개인 설정까지 포함한 100% 원복은 미달**이다.

## 2A 대조와 실패 경로

[추가 검사](stress.json)에서 x64의 선택적 4배 확장 요청만 실패로 모의한 시험용 헤더를 사용했다. 원본처럼 6회 확장했고 전체 트리 SHA-256이 같았다. 실제 시스템 메모리 고갈 시험은 아니다. x86과 x64를 섞어 동시에 4개씩 8번 실행한 독립 컨트롤러 32개도 모두 합성 원본과 일치했다. 각자 고유한 공유 메모리를 사용했다. 같은 공유 트리에 대한 다중 작성자의 동시 변경이나 블록 교체의 안전성을 입증하지는 않는다.

게임 종료 후 같은 4,405개 루트를 실제로 다시 열거한 x64 컨트롤러 시험은 설치본→2A→2B→2B→2A→설치본 순이다. 평균은 각각 6.0186초, 5.2276초, 5.2311초였다. 초반에 파일 경로 감사와 일부 겹쳤다. [빌드·감사 종료 후 독립 8회](repeat.json)는 2A 평균 4.231891초, 2B 평균 4.176600초다. 이 대조는 같은 입력을 반복 열거한 웜 캐시 조건에 한정된다. 콜드 캐시에서의 효과는 측정하지 않았다. 이 4쌍 중 2쌍만 2B가 빠르다. 서로 다른 조건의 덤프가 14회 모두 일치했다. 게임 실행 전후에는 진단 로그 이름이 바뀌어 덤프 SHA가 서로 다르다. 원본과의 일치는 같은 시점의 같은 입력끼리 판정했다.

2A는 동일한 삽입·조회·확장 최적화에서 병렬 열거만 제외한 대조군이다. 비교 시간에는 컨트롤러 기동과 덤프 비용도 들어간다. 2A의 실게임 수치는 없으므로 야외 ABBA의 개선을 2B 고유 효과로 해석하지 않는다. 추가 이득이 작고 순서에 따라 방향이 바뀌므로 다음 실게임 후보로는 구현이 단순한 2A를 우선한다.

## 실게임 구성과 야외 ABBA

SkyrimSE 1.6.1170.0, MO2 2.5.2, TKL - MUNG ADDON - SPS Test에서 수행했다. 사용자 지정 Combo 3종이 켜지고 두 엔진 옵션이 꺼진 기존 EngineTrial 1.2.1.5 H1의 A 구성을 공통으로 썼다. KidTrial, OarBatch, FclCompletion만 추가 활성화했고 GlobalLocations와 MasterSize는 비활성이다. 해당 DLL의 SHA-256은 `457A8541F8E32636519C67D0EF9157959182EF31B2EC7B4BE1EDEB81DE30DAB5`, INI는 `36311CB77C7707D7829CC538798CF8FAD4C1BB8C0CF814CDA57A843DAD1451CA`다. Beta 1 ZIP 단독의 신규 측정값으로 사용할 수 없다. A는 이 공통 본체와 설치 alpha.9, B는 이 공통 본체와 Optional 4종이다.

매회 공용 잠금, 프로세스 종료, 45 GiB 이상 커밋 여유, 3초 이상 배경 CPU 평균 2코어 이하를 확인했다. 원본 4종을 백업·검증해 등록하고 B에서만 교체했다. MO2 프로세스 생성부터 SkyrimSE 생성, FCL kInputLoaded, kDataLoaded, 로딩 화면 종료 후 메인 메뉴와 SPS 입력 준비까지 각각 측정했다. TN_autotest_base 첫 로드는 별도이며 HUD 준비 뒤 35초 동안 전투 상태를 관찰했다. 소유권을 재확인한 게임에만 qqq를 한 번 전송했다.

| 실행 | MO2→게임 | 게임→입력 | 입력→데이터 | 데이터→메뉴 | 메뉴 합계 | 첫 로드 | 35초 내 전투 |
|---|---:|---:|---:|---:|---:|---:|---|
| A1 | 17.748 | 22.623 | 27.580 | 29.124 | 97.075 | 27.100 | 있음 |
| B1 | 15.127 | 17.304 | 24.989 | 22.288 | 79.708 | 24.478 | 없음 |
| B2 | 15.468 | 17.065 | 26.601 | 22.342 | 81.476 | 25.546 | 있음 |
| A2 | 16.556 | 18.581 | 25.522 | 22.498 | 83.157 | 23.653 | 있음 |
| A 평균 | 17.152 | 20.6021 | 26.551 | 25.8109 | 90.116 | 25.3765 | 2/2 |
| B 평균 | 15.2975 | 17.1844 | 25.795 | 22.3151 | 80.592 | 25.012 | 1/2 |
| B−A | −1.8545 | −3.4177 | −0.756 | −3.4958 | −9.524 | −0.3645 | |

단위는 초이며 개별 구간 반올림으로 합계와 차이가 날 수 있다. 후보의 메뉴 단축은 첫 쌍 17.367초와 역순 쌍 1.681초다. MO2→게임은 각각 2.621초와 1.088초 단축됐다. A1의 게임 이후 구간이 특히 길어 9.524초 전체를 USVFS의 반복 가능한 효과로 볼 수 없다. 첫 로드는 쌍별 −2.622초와 +1.893초로 방향이 달랐다. 야외 네 번의 인벤토리·퀘스트·MCM·SkyUI·플레이어·난이도 지문이 모두 같았고 전투 발생은 달랐다.

B 평균은 60초보다 20.592초 길고 20초 미만에 도달하려면 60.592초보다 더 줄여야 한다. B의 MO2→게임 15.2975초가 모두 사라진다고 가정해도 65.2945초다. 다음 성능 검증은 게임 내부 구간을 함께 줄여야 하며 동일 구성 반복과 캐시 상태별 분리가 필요하다. 과거 74.4553초는 엔진 옵션 두 개가 켜진 별개 실험이다.

## 실내와 복구 대조

| Save120 | MO2→게임 | 게임→입력 | 입력→데이터 | 데이터→메뉴 | 메뉴 합계 | 첫 로드 |
|---|---:|---:|---:|---:|---:|---:|
| Ai | 16.787 | 19.435 | 27.138 | 23.875 | 87.235 | 18.273 |
| Bi | 14.989 | 20.157 | 26.839 | 24.836 | 86.821 | 18.807 |

드래곤스리치에서 메뉴는 0.414초 단축되고 첫 로드는 0.534초 늘었다. 두 번 모두 36회 표본에서 전투·적대 액터가 없었다. 리버우드 기준과는 인벤토리·플레이어가 다르지만 두 실내 실행의 6종 지문이 모두 일치했다. Bi 최초 배경 CPU는 2.01코어였고 대기 후 1.04코어에서 실행했다.

6회 모두 MO2 및 게임 PID에 대응하는 버전, 초기화 성공, 첫 자식이 연결한 트리 보고값 562,381을 확인했다. 매번 SkyrimDiag의 임시 쓰기 탐색 파일 읽기 실패가 2건 있었고 A와 B가 같았다. 나머지 실패 메시지는 없었다. 7종 로그를 매회 다시 해석하고 전체 [비교 JSON](comparison.json)을 재생해 바이트 일치를 확인했다. B2의 Git 상태 기록 차이는 측정 중 추가한 tests/test_usvfs_optional.py 한 건이었다.

공용 잠금에서 등록한 원본 USVFS 4종의 해시·길이·수정 시각, MO2 INI, 보호 대상 모드와 프로필 해시, 세이브 355개 및 스크린샷 288개의 지문, D3D·폰트 캐시가 복구 검사에 통과했다. 모든 실행 후 Root Builder 정리와 프로세스 종료를 확인했다. 실게임에서 추가한 본체 두 파일은 매번 휴지통으로 보냈다. 마지막 [추가 검사](audit.json)에서 SSEEdit가 처음 만든 빈 SSEEdit Cache 폴더도 발견했다. 사전 목록 부재, 생성 시각과 비어 있음을 확인하고 다시 잠금을 얻어 등록한 후 휴지통으로 보냈다. 최종 잠금은 해제됐다.

**전체 원복은 실패했다.** [확장 감사](audit.json)는 기존 `nr_fg` 로그 6개의 삭제와 미복구를 확인해 종료 코드 1을 반환한다. `removed.tsv`에 기록된 6개가 최종 목록에서 모두 사라졌고 다른 이름의 로그 6개가 추가됐다. 두 목록은 `upscaler_log_names`에 구분해 기록했다. 활성 모드 안에서는 경로 추가·삭제가 없었다.

| 실행 전후 모두 존재하는 파일 | 검사 수 | 수정 시각이 기준 시각 이상인 파일 | 구성 |
|---|---:|---:|---|
| `mods\` | 274,823 | 53 | INI 39, 로그 12, XML 1, JSON 1 |
| `overwrite\` | 6,958 | 18 | CalamityAffixes·HeelsFix 설정 3, 셰이더 캐시 3, devbench 2, Tullius CTD 진단 로그·JSON 9, 로컬 저장소 공유 메모리 1 |

`overwrite` 제자리 갱신 18개의 상대 경로와 수정 시각은 `overwrite_mtimes`에 담았다. 새 로그 6개는 이 수에서 제외했다. 기준 시각은 첫 SSEEdit 실행을 위한 MO2 기동 시각인 2026-12-16 05:03:29.776077 KST다. 수정 시각만으로 실제 내용 차이나 작성 주체를 판정할 수 없다. PGLite_Variants.json은 기존 wave3bTrial/B5/control.json의 SHA-256과 일치했다. 나머지 전체와 외부 도구 개인 설정의 실행 직전 내용은 확보하지 못했다. 재시험 전에는 복제 인스턴스를 사용하거나 모든 쓰기 대상과 순환 로그까지 포함한 전체 스냅샷을 확보해야 한다.

보관 경로 `$archive = 'G:\skyrim-build\SkyrimStartup\usvfsOptional'`에서 `python -B -X utf8 -m startup.usvfsOptional.audit --replay $archive "$archive\final-check.tsv"`로 재집계했다. `manifest.tsv`와 `final-check.tsv`의 해시를 보관한 입력·감사 기록과 대조했다. TSV에는 경로만 있어 양쪽에 남은 파일의 수정 시각은 재검사 시점에 파일 시스템에서 읽었다. 이후 파일이 변경되면 재집계 결과도 달라질 수 있다.

## 재현과 보관

[동봉 소스 재빌드](rebuilt.json)는 ZIP을 독립 경로에 풀고 동봉된 build.ps1로 x64·x86 DLL과 프록시를 다시 만들었다. 버전과 이름·ordinal이 일치했고 두 DLL의 합성 API 덤프가 설치 원본과 일치했다. 재빌드 SHA-256 자체는 다르므로 바이너리 단위의 재현 빌드로 주장하지 않는다. 베타 1의 기존 ZIP 검증과 Optional ZIP 검증을 통과했고 1.1.0 ZIP도 기존 해시가 유지됐다. 초기 Python 전체 696개와 감사 회귀 테스트 2개를 추가한 재검증 698개가 각각 통과했다. 설치본과 배포 후보의 원본 SHA-256은 각각 identity.json과 package.json에 기록했다. 재빌드와 추가 검사는 게임 종료 후 실행했다.

압축본 [검증 기록](package.json)과 [설치·복구 및 대응 소스 안내](../../startup/usvfsOptional/README.md)를 함께 본다. ZIP 안의 source/src에는 원본 저장소의 추적 파일 전체를 넣고 네 변경 파일을 후보로 대체했다. QA 전용 CMake 추가 대상은 배포 파일의 빌드에 필요하지 않다. Git 태그와 원본 4개의 동일한 export는 원본 배포 파일의 컴파일 이력을 증명하지 않는다.

PowerShell 7, VS 18 Community, MSVC 19.50, Windows SDK, CMake, Ninja, vcpkg, Git, Python 3.13과 pefile로 검사했다. 저장소 루트에서 아래 명령은 **새 외부 작업 폴더**로 재현한다. 모드 목록은 인스턴스가 유휴 상태일 때 읽는다. 마운트 테스트용 폴더는 빌드 경로 아래에만 만든다. 실험 시점과 내용이 바뀌면 원본과 후보를 같은 새 입력으로 재대조한다.

```powershell
$b = 'G:\skyrim-build\SkyrimStartup\usvfsOptional\repeat'
$mo = 'G:\TAKEALOOK'
$prof = 'TKL - MUNG ADDON - SPS Test'
pwsh -NoProfile -File startup/usvfsOptional/build.ps1 -Root $b -QA
New-Item -ItemType Directory -Path "$b\installed","$b\fixture\a","$b\fixture\target"
New-Item -ItemType Junction -Path "$b\fixture\a\link" -Target "$b\fixture\target"
Copy-Item "$mo\usvfs*.dll","$mo\usvfs_proxy*.exe" "$b\installed"
python -B -X utf8 startup/mo2/inventory.py $mo $prof "$b\manifest.tsv" > "$b\input.json"
python -B -X utf8 -m startup.usvfsOptional.identity "$b\installed" "$b\candidate" "$b\identity.json"
python -B -X utf8 -m startup.usvfsOptional.offline $b "$b\offline.json"
python -B -X utf8 -m startup.usvfsOptional.alias $b
pwsh -NoProfile -File startup/usvfsOptional/build.ps1 -Root "$b\serial" -Arch x64 -Serial
python -B -X utf8 -m startup.usvfsOptional.stress $b > "$b\stress.json"
python -B -X utf8 -m startup.usvfsOptional.stress $b --repeat
```

이후 명령은 **이번 실측에 사용한 보관본** 전용이다. 패키지 검증은 실제 빌드 루트의 원본·의존성·후보와 저장소의 패치, 검증된 4종 해시를 다시 대조한다. 다른 시점의 재빌드 바이너리로 이번 시험 해시를 대체하지 않는다.

```powershell
$d = 'G:\skyrim-build\SkyrimStartup'
python -B -X utf8 -m startup.usvfsOptional.package verify "$d\dist_opt\USVFS-Optional-0.5.7.2-pr99-alpha.9-opt.2b-23C5F492D2.zip"
python -B -X utf8 -m startup.suite.package_suite --beta1 verify "$d\dist\ActiveStartupSuite-AE1170-v1.2.0-beta.1-83110D20AA.zip"
python -B -X utf8 -m startup.usvfsOptional.compare --replay
python -B -X utf8 -m unittest discover -s tests -p "test_*.py"
```

개인 경로와 세이브 정보가 있는 실행별 로컬 증거는 `.local/opt2b{A1,B1,B2,A2,Ai,Bi}/B1/` 아래에 있다. 마지막 B1은 기존 한 회 측정기의 디렉터리 이름이며 조건은 상위 디렉터리와 바이너리 해시, 실제 USVFS 버전으로 판정한다. usvfs.log 원본, logs의 7종 로그와 live.json, 부하·메뉴·월드·종료 증거를 유지했다. skse64.log는 동일 Windows 사용자 DPAPI로 보호했다. `.local/opt2bSmoke/`에는 외부 도구의 로컬 증거를 보관했다. 이 파일들은 배포 ZIP에 넣지 않았다.
