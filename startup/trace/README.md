# SkyrimLoadTrace

Skyrim SE 1.6.1170 x64에서 모드팩 시작 중 레코드를 처리하는 시간을 잰다. 플레이용 가속 기능은 없다. 게임 EXE, 플러그인 파일, 세이브에 쓰지 않는다. 시험 프로필에서만 사용한다.

## 수집 범위

- SKSE의 `kInputLoaded`에서 계측을 시작하고 이 DLL이 `kDataLoaded`를 받으면 중단한다. 여러 플러그인이 순서대로 메시지를 받으므로 다른 로그의 같은 메시지와 시각 차이가 날 수 있다.
- CommonLibSSE-NG의 `TESForm`을 첫 기반 클래스로 갖는 120종에 대해 `Load`, `LoadPartial`, `LoadEdit` 및 `InitItemImpl`을 관측한다. [등록 목록](Plugin.cpp)에서 지원 범위를 확인할 수 있다. `MSTT`처럼 첫 기반 클래스가 다른 유형과 직접 호출 등은 빠진다.
- 각 스레드에서 가장 바깥 호출만 잰다. 대기와 내부 작업이 포함되며 한 호출이 레코드 하나를 의미하지는 않는다. 원래 처리 함수의 반환값을 그대로 돌려준다. 계측을 중단한 뒤에는 원래 함수로 바로 전달하고 게임 종료 시 해제된다.
- 로드 계열은 호출 직전 `TESFile`에 전달된 파일명으로 집계한다. 초기화는 소유 파일을 추정하지 않는다. 시간 측정에는 단조 시계를 쓰고 구간 경계는 시스템 시각과 맞춘다. 같은 스레드·메서드·유형·파일의 호출은 최대 10ms 단위로 합치며 긴 호출 하나를 임의로 쪼개지 않는다. 합계에는 호출 사이 빈 시간이 들어가지 않는다.
- `-WorldIds` 진단 빌드는 월드스페이스 초기화 직전의 런타임 FormID와 처리 구간을 추가로 기록한다. 이 시간은 이미 초기화 합계에 포함된다. 런타임 ID는 같은 로드 순서에서만 대조한다.

## 빌드

Windows x64 개발자 PowerShell에서 [MSVC 빌드](build-msvc.ps1)를 사용한다. 이번 환경에서 xmake 3.0.6이 새 대상을 구성하다 종료돼 기존 [프로젝트](../../README.md)에서 빌드한 `build/windows/x64/releasedbg/commonlibsse-ng.lib`와 같은 구성의 의존성을 MSVC에 직접 지정했다. 아래 경로는 실제 설치 위치로 바꾼다. DirectXMath는 헤더가 있는 폴더, 나머지는 include와 lib가 있는 폴더다.

```powershell
.\startup\trace\build-msvc.ps1 -CommonLibRoot 'D:\src\commonlibsse-ng' -DirectXMathInclude 'D:\deps\DirectXMath\include\directxmath' -DirectXTKRoot 'D:\deps\DirectXTK' -SpdlogRoot 'D:\deps\spdlog' -WorldIds
```

기본 결과물은 `SkyrimLoadTrace.dll`이다. `-WorldIds` 빌드는 `SkyrimLoadTraceWorld.dll`로 만들어지며 시험 시 파일명을 `SkyrimLoadTrace.dll`로 맞춘다. 둘은 동시에 쓰지 않는다. 기존 모드와 겹치지 않는 임시 MO2 모드의 `SKSE/Plugins`에 한 개만 넣는다. 게임 버전에 맞는 SKSE와 Address Library가 필요하다. 로그는 문서 폴더의 Skyrim Special Edition/SKSE/SkyrimLoadTrace.log에 남는다. 게임 종료 후 임시 모드를 해제한다.

## 오프라인 분석

`metrics.py`는 수집 파일을 읽고 `report.py`는 이 프로젝트의 실행별 자료를 결합한다. Python 3.10 이상을 사용한다. 분석 시 게임을 실행하지 않는다. 반복 실행 원본은 프로젝트 내부 `.local/traceTrial`에 보관한다. 이 자료에는 프로필명, 파일명, 게임 로그가 포함되어 있다.

```powershell
$t = '.local\traceTrial'
python -X utf8 startup/trace/report.py "$t\control1" "$t\trace1" "$t\trace2" "$t\control2" --plugins "$t\original-plugins.txt" --implicit "$t\implicit.txt" --out verification/trace
python -X utf8 startup/trace/report.py "$t\trace3" --worlds "$t\worlds.json" --out verification/trace/world
python -X utf8 -m unittest discover -s tests -p "test_*.py"
```

- 회차별로 `session.json`, DevBench 메뉴 검증, `profile_start.py` 및 `early.py`가 읽는 로그가 필요하다. 상위 폴더의 `process.csv`는 프로세스와 스레드의 누적 CPU 시간 및 프로세스 읽기 횟수·크기를 담는다. `system.csv`는 시스템 부하 자료다. 이 프로젝트의 `sample.py --threads`와 `cpu_sample.py`로 기록했다.
- `--worlds`에는 해당 프로필의 houseCARL WRLD 전체 조회 결과를 summary JSON으로 넣는다. 모든 런타임 ID가 일대일로 대응해야 이름을 붙인다. 마지막으로 레코드를 덮어쓴 파일에 초기화 시간을 귀속하지 않는다.
- 두 조건의 SKSE 로드 목록에서 계측기만 제외하고 나머지 이름·버전과 프로필, 플러그인 목록, KID 및 USVFS 해시를 비교한다. 서로 다른 계측 빌드를 한 비교에 넣지 않는다. `--plugins`와 `--implicit`은 실행 전 plugins.txt 및 houseCARL이 보고한 암묵적 활성 플러그인 목록이다.
- Community Shaders 로그의 마지막 `BSShader::LoadShaders called on`부터 첫 `Saved disk cache info`까지를 선택한다. 이 구간에서 양쪽 경계에 2ms와 시계 차이를 더한 여유를 둔다. 불확실한 묶음은 `ambiguous`에 분리한다. 외부 로그 시각, 계측 시계, 메인 스레드, 행 개수와 누락 표시도 확인한다.
- `cache_writer`는 종료 로그를 쓴 스레드의 식별용 표기다. 해당 스레드의 모든 작업이 셰이더 캐시 쓰기라는 의미는 없다. `main`은 SKSE 로더가 알려 준 메인 스레드다. `gaps`는 해당 스레드에서 계측된 호출이 없었던 구간의 하한이다. 다른 작업이나 파일 읽기가 계속될 수 있다.
- CSV의 `calls`는 호출 수, `ms`는 호출 시간 합, `peak_ms`는 가장 긴 호출 하나의 시간이다. `observed_runs`는 그 행을 관측한 회차 수다. 누락은 빈칸으로 남기며 중앙값에는 실제로 관측된 회차만 쓴다. 초기화의 파일명은 빈칸이다.

## 초기 읽기, 셀 및 주문 계측

빌드 명령의 `-WorldIds`를 아래 옵션 중 하나로 바꾼다. 시험 시에는 생성한 DLL 하나만 `SkyrimLoadTrace.dll` 이름으로 사용한다. [실측 결과](../../verification/io/RESULTS.md)에 실험별 조건이 있다.

- `-Breakdown`은 `SkyrimLoadTraceDetail.dll`을 만든다. [수집 코드](Breakdown.inl)에서 입력 로드부터 첫 관측 레코드까지의 리소스 열기·읽기와 월드별 CPU 시간, 내부 셀 시간을 수집한다. 스레드와 경로, 동작, 결과가 같은 요청을 최대 2ms 단위로 묶는다. `tiny`는 요청이 4바이트 이하인 읽기 횟수다.
- `-CellDetail`은 `SkyrimLoadTraceCells.dll`을 만든다. 위 항목과 함께 셀 진입 시점의 참조·오브젝트 수, 대형 참조 매핑 크기의 전후 값 및 셀 내부 호출 시간을 기록한다. 셀 내부 시간은 이미 셀 및 월드 시간에 포함된다.
- 선택 사항인 [build-lookup.ps1](build-lookup.ps1)은 이 프로젝트에서 [기존 tkl.2 패키지](../../verification/lookup/package.json)의 해시를 검사한 후 별도 폴더에서 x64 진단판을 만든다. lookup 빌드의 vcpkg 의존성, x64 MSVC, Ninja가 필요하다. 자동 설치하지 않는다. 진단판과 위 계측기 중 하나를 함께 쓰면 게임 안에서 `lookupDrivePath` 구간을 추가 수집한다. 경로 이름은 가상 Data 하위만 남긴다. 적중은 트리 조회 결과다.
- `-SpellCheck`는 `SkyrimLoadTraceSpells.dll`을 만든다. 다른 옵션과 함께 쓰지 않는다. [메뉴 이벤트 수집기](SpellCheck.cpp)는 첫 메인 메뉴에서 주문 플래그, 키워드 및 순서가 있는 효과 목록을 읽는다. 기본 효과 ID, 강도 비트값, 범위와 지속 시간을 비교한다. 다른 레코드와 개별 효과의 조건은 검사 범위 밖이다.

`pulses.py`는 DevBench에서 확인한 PID와 생성 시각이 일치할 때 프로세스 카운터를 약 12ms 간격으로 수집한다. 작업 폴더의 `ours.json`에 있는 실행 정보와 psutil이 필요하다. `pulse.csv`가 있으면 읽기 횟수의 80% 이상이 포함되는 가장 짧은 관측 구간을 찾는다. 서로 다른 계측 빌드는 따로 분석한다. 주문 비교에서 `--inventory`를 생략하면 효과 ID 차이가 하나라도 있을 때 실패한다. 해당 로드 순서의 [houseCARL 목록](../../verification/io/spell_inventory.json)을 지정하면 NSV 번호 차이를 분류하고 엄격한 비교 결과도 남긴다.

```powershell
$t = '.local/ioTrial'
python -X utf8 startup/trace/replay.py .local/traceTrial/trace1 .local/traceTrial/trace2 .local/traceTrial/trace3
python -X utf8 startup/trace/io_report.py "$t/trace4" --worlds "$t/worlds.json" --out verification/io/stock
python -X utf8 startup/trace/io_report.py "$t/trace2" --worlds "$t/worlds.json" --out verification/io/vfs
python -X utf8 startup/trace/io_report.py "$t/trace3" --worlds "$t/worlds.json" --out verification/io/deep
python -X utf8 startup/trace/spell_check.py "$t/trace5" "$t/trace6" --inventory verification/io/spell_inventory.json
```

## 그래픽 장치 생성 전 파일 조회와 INI 비교

[실측 결과](../../verification/pred3d/RESULTS.md) · [INI 시험판 설명](INI_TEST.md)

`build-msvc.ps1`의 단독 옵션 세 가지를 추가했다. 시험 중에는 각각의 결과 DLL 하나만 `SKSE/Plugins/SkyrimLoadTrace.dll` 이름으로 사용한다.

- `-BeforeD3D`는 기존 통계 전용 tkl.2-io가 필요하다. SKSE의 kPostLoad부터 kInputLoaded까지 경로 조회를 수집하고 kDataLoaded에서 출력한다. 원래의 상세 기록과 이 빌드는 [같은 경로 인코더](LookupRows.inl)를 쓴다. [재생기](pred3d.py)는 Faster Cell Lookup과 SkyrimUpscaler가 남긴 시각으로 분석 구간을 자른다. Windows 프로세스 I/O 횟수는 경로별 조회 수와 일대일로 대응하지 않는다. VFS 조회 시간은 디렉터리 트리 탐색만 포함한다.
- `-IniAudit`와 `-IniFast`는 기존 MO2 DLL에서 작동한다. 전자는 원래 설정 처리 함수를 모두 호출하고, 후자는 [조건을 충족하는 키](IniMiss.h)만 별도로 처리한다. 각 INI 순회에서 이름과 호출 전후 값, 반환값을 순서대로 FNV-1a 방식으로 요약한다. 비교 스크립트는 순서, 파일명, 집계와 지문에 SHA-256을 적용한다. 이 검사는 메모리 전체와 모든 부수 효과를 비교하지 않는다. 결과가 달라지거나 플러그인 구성이 바뀌면 패키지를 만들지 않는다.

기존에 수집한 로컬 세션 재생 예시다. 아래 명령은 게임을 제어하지 않는다.

```powershell
$t = '.local/preD3DTrial'
python -X utf8 startup/trace/pred3d.py "$t/early1" --output verification/pred3d/early1-window.json
python -X utf8 startup/trace/pred3d.py "$t/fast2" --counters-only
python -X utf8 startup/trace/ini_compare.py "$t/audit1" "$t/fast1" "$t/fast2" "$t/audit2" --output verification/pred3d/comparison.json
python -X utf8 startup/trace/ini_pack.py $CommonLibRoot
```

