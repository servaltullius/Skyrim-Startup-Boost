# ActiveStartupSuite 1.1.0

Skyrim Special Edition **1.6.1170**의 시작 시간을 줄이는 SKSE 플러그인입니다. 시작 가속 기능 12개를 DLL 하나와 INI 하나로 묶었습니다.

## 요구 사항

| 항목 | 조건 |
|---|---|
| 게임 | Skyrim Special Edition **1.6.1170**. 다른 실행 파일 버전에서는 플러그인이 스스로 로드를 거부합니다. |
| SKSE | SKSE64 **2.2.8** (1.6.1170용) |
| Address Library | **Address Library for SKSE Plugins** (1.6.1170용 `versionlib-1-6-1170-0.bin`). 필수입니다. 통합 진입점과 ChildWalk·SkyPatcherForms·Placement·InitWait·FontCache·VMSync·IniCache가 주소 ID로 게임 함수를 찾습니다. 파일이 없으면 시작 중 오류 창이 뜨고 게임이 종료됩니다. |
| 런타임 | Microsoft Visual C++ 재배포 패키지(x64) 최신판, **14.50 이상**. 이 DLL은 MSVC 14.50 도구 집합(Visual Studio 2026)으로 빌드했고, Microsoft는 설치된 재배포 패키지가 빌드에 쓴 도구 집합과 같거나 더 새 버전이어야 한다고 안내합니다. 예전 2015–2022 재배포 패키지(14.4x 이하)는 이 조건에 맞지 않습니다. `MSVCP140.dll`, `MSVCP140_ATOMIC_WAIT.dll`, `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`을 시스템에서 불러오며 이 ZIP에는 들어 있지 않습니다. |
| SkyPatcher (선택) | SkyPatcherForms 모듈은 시험 팩의 SkyPatcher 6.4.1 DLL 한 빌드(파일 SHA-256 `8A1CD86768551F7F353C1F53E84F8C7D1C3EE5E33C2FAD8487B0F2B2C4BA8AE6`)에서만 켜집니다. 다른 빌드에서는 이 모듈만 쉬고 로그에 경고를 남깁니다. |
| Keyword Item Distributor (선택) | KidIndex가 지원하는 3.4.0.1 DLL의 SHA-256은 `E7526B84193E04CAB0B73735698311A36C0851C3726C7EF6CF57E2C6AA2065CE`입니다. |
| Compass Navigation Overhaul (선택) | CompassWait가 지원하는 2.2.0 DLL의 SHA-256은 `4449723B381FA111FA8F21BFDE4E899DCE53001308F0CC1920C55033BF0F51BA`입니다. |
| 모드 관리자 | Mod Organizer 2 또는 Vortex (수동 설치도 가능) |

## 설치

이 ZIP은 게임 `Data` 폴더 기준 구조입니다. 안에는 아래 파일만 있습니다. 스크립트, 실행 파일, 다른 DLL, 표시용 빈 파일은 없습니다.

```
SKSE/Plugins/ActiveStartupSuite.dll
SKSE/Plugins/ActiveStartupSuite.ini
Docs/ActiveStartupSuite/README.md
Docs/ActiveStartupSuite/THIRD_PARTY_NOTICES.txt
Docs/ActiveStartupSuite/manifest.json
```

- **MO2**: `Install a new mod from an archive`로 ZIP을 설치하고 왼쪽 모드 목록에서 체크합니다.
- **Vortex**: ZIP을 Mods 화면에 끌어 놓고 Install, Enable, Deploy 순서로 진행합니다.
- **수동**: 압축을 게임의 `Data` 폴더에 풉니다.

`manifest.json`에는 각 파일의 크기와 SHA-256이 있습니다.

## 내장 모듈 12종

동작 구간은 SKSE 메시지 이름으로 적었습니다. `kPostLoad`(SKSE 플러그인 로드 직후), `kPostPostLoad`(모든 플러그인 로드 완료), `kInputLoaded`(입력 로드), `kDataLoaded`(데이터 로드 완료), 메인 메뉴 순서로 옵니다.

| INI 섹션 | 하는 일 | 동작 구간 |
|---|---|---|
| `[ActiveStartup]` | 로드 시 약 16ms 동안 CPU별 유휴 시간을 재서 메인 스레드를 가장 한가한 코어(고성능 코어 우선)에 둡니다. 프로세서 그룹이 여럿이거나, CPU가 4개 미만이거나, affinity나 CPU set이 이미 지정됐으면 바꾸지 않습니다. | 플러그인 로드 → `kPostPostLoad`에 원래 affinity로 복원 |
| `[ToolhelpFast]` | 스레드 목록 조회(`CreateToolhelp32Snapshot`, `Thread32First/Next`)를 MinHook으로 가로챕니다. 스냅숏은 매번 실제로 만들되 그 결과를 한 번 매핑해 두고 바로 읽습니다. 핸들 정리를 위해 KernelBase `CloseHandle`도 가로챕니다. 검증에 실패한 호출은 원래 함수로 넘깁니다. | 플러그인 로드 → 게임 종료 |
| `[ChildWalk]` | 데이터 로드 중 플레이어에게 붙는 자식 목록 추가를 색인으로 처리합니다. 결과가 엔진과 다르거나 다른 스레드에서 호출되면 그 뒤로는 엔진 경로만 씁니다. | `kInputLoaded` → `kDataLoaded` |
| `[SkyPatcherForms]` | SkyPatcher의 `플러그인\|ID` 폼 해석 호출 26곳(SPELL·ENCH·SCROLL 규칙)을 실행 중 메모리 색인으로 돌립니다. 키마다 처음 8회와 이후 256회마다 원본과 대조하고 어긋나면 멈춥니다. 요구 사항의 SkyPatcher 빌드에서만 켜집니다. | `kInputLoaded` → 메인 메뉴 |
| `[Placement]` | 메인 스레드와 게임의 초기화 작업 스레드를 각각 한 코어에 둡니다. 메인 스레드는 `kInputLoaded`에 복원합니다. 작업 스레드는 메뉴 전에 끝나는 스레드라 따로 되돌리지 않습니다. | `kPostPostLoad` → `kInputLoaded`(메인 스레드) |
| `[InitWait]` | 초기화 메시지 루프의 `Sleep(0)` 바쁜 대기를 1ms 메시지 대기로 바꿉니다. 대기 오류가 나면 원래 `Sleep(0)`으로 돌아갑니다. | `kInputLoaded` → 메인 메뉴 |
| `[D3DCache]` | 로드된 `d3dcompiler*.dll`의 `D3DCompile`/`D3DCompile2` 결과를 캐시합니다. 새 결과는 한 번 더 컴파일해 바이트가 같을 때만 저장합니다. | `kPostLoad` → `kInputLoaded`(컴파일 중이면 `kDataLoaded`) |
| `[FontCache]` | Scaleform 글꼴 태그의 글리프 파싱 결과를 태그 SHA-256 기준으로 캐시합니다. 설치 중 실패하면 패치를 되돌리고, 구간이 끝난 뒤에는 원래 함수로 넘깁니다. | `kPostPostLoad`에 설치·캐시 읽기, `kInputLoaded` → `kDataLoaded`에 적중 |
| `[VMSync]` | 속도 기능이 아니라 경합 방지입니다. 백그라운드 스크립트 데이터 로드와 퀘스트 별칭 교체 사이의 경합을 막습니다. `kDataLoaded`에 시작 단계 잠금을 풀고, 이미 시작된 백그라운드 작업은 끝날 때까지 계속 동기화합니다. | `kPostPostLoad` → 게임 종료 |
| `[KidIndex]` | KID 3.4.0.1의 키워드 분배 규칙을 미리 분류합니다. 필터 판정, 의존 순서와 키워드 추가는 KID가 담당합니다. | 데이터 알림 → 메인 메뉴 |
| `[CompassWait]` | Compass Navigation Overhaul 2.2.0의 초기 대기 6초를 한 번 건너뜁니다. | 플러그인 초기화 → 모든 플러그인 로드 |
| `[IniCache]` | `Data` 폴더 INI를 읽을 때 그 파일에 없는 숫자 설정의 엔진 조회를 건너뛰고 앞서 관찰한 결과를 재사용합니다. 설정 값을 쓰지 않습니다. | `kPostPostLoad` → `kInputLoaded` |

**모듈마다 안전장치가 다릅니다.**

- ChildWalk·SkyPatcherForms·Placement·InitWait·FontCache는 대상 코드(SkyPatcherForms는 SkyPatcher.dll 파일)의 해시가 다르면 손대지 않습니다.
- ToolhelpFast는 해시 대신 실행 중 동작 시험을 통과해야 켜집니다.
- D3DCache는 이름이 `d3dcompiler`로 시작하는 DLL을 모두 대상으로 하고, 컴파일러 DLL 해시는 캐시 키로만 씁니다.
- VMSync는 검증에 실패하면 게임 분기를 고쳐 백그라운드 스크립트 로드 대신 동기 로드 경로를 쓰게 합니다.
- IniCache는 별도 검증 없이 `INISettingCollection`의 읽기 함수 두 개를 가로챕니다.
- ActiveStartup은 게임 코드를 고치지 않습니다.
- 모듈 콜백에서 C++ 예외가 나면 그 모듈만 로그를 남기고 넘어갑니다. 가로챈 코드 안의 접근 위반 같은 오류는 게임을 종료시킬 수 있습니다.

SKSE 트램펄린이 256바이트보다 작으면 FontCache·VMSync·Placement·InitWait·ChildWalk를 끕니다. MinHook 초기화에 실패하면 ToolhelpFast·D3DCache를 끕니다.

KID와 CNO는 선택 사항입니다. KidIndex와 CompassWait는 각각 검증한 DLL 파일과 해당 함수의 해시가 일치할 때만 작동합니다. 원본 DLL을 교체하지 않습니다. 검사한 코드가 달라졌거나 버전이 다르면 해당 기능을 건너뜁니다.

CompassWait를 켜면 가상 Data 폴더에서 확인한 CNO 2.2.0 DLL을 SKSE의 일반 로드 시점보다 먼저 메모리에 올릴 수 있습니다. SKSE 초기화 함수는 기존 순서대로 한 번 호출됩니다. 통합판이 추가로 얻은 로더 참조는 플러그인 로드가 끝날 때 해제합니다. 다른 나침반 대기 수정 모드와 함께 사용하거나 로드 순서를 그대로 유지하려면 이 기능을 끄세요.

## INI 설정

- `[KidIndex]`에서 `Audit=1`을 선택하면 KID가 모든 규칙을 검사합니다. 로그의 `KID_DONE`에서 `missed`는 가속 시 제외했을 규칙 중 실제로 통과한 횟수입니다. 0보다 크면 해당 기능을 끄세요. 기본값 `Audit=0`에서는 제외한 규칙을 검사하지 않으므로 0으로 표시돼도 누락 여부를 알 수 없습니다.
- 나침반이나 HUD가 정상적으로 나타나지 않으면 `[CompassWait]`에서 `Enabled=0`을 설정하고 게임을 다시 시작하세요.

설정 파일은 DLL 옆의 `ActiveStartupSuite.ini`입니다. 없으면 `<게임 폴더>\Data\SKSE\Plugins\ActiveStartupSuite.ini`를 읽습니다. 바꾼 설정은 게임을 다시 시작해야 적용됩니다.

- **전체 끄기**: `[General]`의 `Enabled=0`. SKSE 초기화와 트램펄린 할당도 하지 않고 로그에 `SUITE_INIT1 disabled=1` 한 줄만 남깁니다.
- **모듈 끄기**: 해당 섹션의 `Enabled=0`. 나머지 모듈은 그대로 동작합니다.
- **값**: `1/true/yes/on`, `0/false/no/off` (대소문자 무시). 알려진 키에 잘못된 값을 쓰면 무시하고 개수를 로그에 남깁니다. 64 KiB를 넘는 INI는 무시하고 기본값(전부 켜짐)을 씁니다.
- **철자 주의**: 모르는 섹션이나 키는 경고 없이 무시합니다. 예를 들어 `Enable=0`이라고 쓰면 모듈은 켜진 채로 남습니다.
- **`Audit=1`** (ChildWalk, SkyPatcherForms, FontCache, IniCache): 검증용입니다. ChildWalk·SkyPatcherForms·FontCache는 가속 대신 원본 경로를 실행하면서 대조만 하므로 시작이 빨라지지 않습니다. IniCache는 기본 재사용을 유지한 채 결과 지문 계산과 확장 예측 검증을 더합니다. 평소에는 `0`으로 둡니다.
- **`[IniCache]` `Extended`**: `1`(기본)이면 `Skyrim.ini`·`SkyrimCustom.ini`에서 관찰한 값을 학습 자료로 써서, 기본 대상(4 KiB 이하 ASCII 파일)에서 빠진 `Data` 폴더 바로 아래의 16 KiB 이하 INI까지 예측 대상을 넓힙니다. `0`이면 기본 재사용만 합니다.

## 예전 단독 DLL과 함께 있을 때

아래 DLL이 `SKSE\Plugins`에 있거나 이미 로드돼 있으면 해당 모듈은 켜지지 않습니다. 같은 기능이 두 번 걸리지 않게 하려는 것입니다. 로그에는 `SUITE_MODULE1 module=<이름> skipped_legacy=1`이 남습니다. 통합판을 쓰려면 예전 DLL이 든 모드를 끄거나 파일을 지우세요.

| 모듈 | 양보 대상 DLL |
|---|---|
| ActiveStartup | `ActiveStartup.dll`, `ActiveStartupCore.dll`, `ActiveStartupTraining.dll` |
| ToolhelpFast | `ActiveToolhelpFast.dll` |
| ChildWalk | `SkyrimChildWalk.dll` |
| SkyPatcherForms | `SkyrimStartupForms.dll`, `SkyrimStartupFormsLocal.dll`, `SkyrimStartupFormsPrepared.dll` |
| Placement | `SkyrimStartupPlacement.dll`, `SkyrimStartupSchedule.dll`, `SkyrimStartupHandoff.dll`, `SkyrimStartupComplement.dll` |
| InitWait | `SkyrimStartupWait.dll` |
| D3DCache | `StartupD3DCache.dll` |
| FontCache | `StartupFontCache.dll` |
| VMSync | `StartupVMSync.dll` |
| IniCache | `SkyrimLoadTrace.dll`, `SkyrimLoadTraceIniPlus.dll`, `SkyrimLoadTraceSuite.dll`, `SkyrimLoadTraceIniFast.dll`, `SkyrimLoadTraceIniAudit.dll` |

## 로그

`Documents\My Games\Skyrim Special Edition\SKSE\ActiveStartupSuite.log` 한 파일에 모듈별 기록이 남습니다. 정상 시작이면 `SUITE_INIT1 disabled=0 ... modules=12`, `SUITE_DATA1`, `SUITE_MENU1` 줄이 보입니다.

`modules=`는 설정과 초기 충돌 검사 후 시작을 시도한 모듈 수입니다. 실제 동작 여부는 모듈별 로그에서 확인하세요. KID와 CNO가 없거나 지원하지 않는 버전이면 `skipped=`가 남습니다. CNO 대기가 생략됐을 때는 `CNO_DONE skipped_waits=1 disable=0`이 기록됩니다.

## 디스크와 세이브에 남기는 것

- `%LOCALAPPDATA%\SkyrimStartup\D3DCache\startup-v1.bin`: 셰이더 컴파일 캐시. 최대 32 MiB, 1,024항목. 가득 차면 새 항목을 더하지 않습니다.
- `%LOCALAPPDATA%\SkyrimStartup\FontCache\fonts-v1.bin`: 글꼴 캐시. 최대 32 MiB, 글꼴 256개. FontCache `Audit=1`에서 어긋난 캐시를 지우지 못했을 때만 같은 폴더에 `~XXXX.bad` 파일이 생길 수 있습니다.
- `%LOCALAPPDATA%`는 보통 `C:\Users\<사용자>\AppData\Local`입니다. 이 경로에 `Data`나 `overwrite` 폴더, 정션 같은 재분석 지점이 끼어 있으면 캐시를 쓰지 않습니다.
- 나머지 8개 모듈은 디스크에 쓰지 않습니다.
- 세이브와 SKSE 코세이브에 직접 쓰는 코드는 없습니다. 다만 ChildWalk는 데이터 로드 중 플레이어 자식 목록을 엔진 대신 직접 고칩니다. 엔진과 같은 결과인지 검증하며 고치지만, 이 목록은 세이브에 들어가는 게임 상태입니다.

## 제거

1. MO2에서는 모드 체크를 해제하거나 삭제합니다. Vortex에서는 Disable 또는 Remove 뒤 Deploy합니다. 수동 설치했다면 `Data\SKSE\Plugins\ActiveStartupSuite.dll`과 `.ini`, `Data\Docs\ActiveStartupSuite` 폴더를 지웁니다.
2. 선택 사항으로 캐시 폴더 `C:\Users\<사용자>\AppData\Local\SkyrimStartup\`를 지웁니다. 다음 실행에서 캐시를 처음부터 다시 만듭니다.

플러그인을 뺀 상태에서 이 플러그인으로 만든 세이브를 불러오는 경우는 따로 시험하지 않았습니다.

## 1.1.0 실측 결과와 한계

Skyrim 1.6.1170, SKSE 2.2.8, MO2 한 프로필에서 활성 모드 4,404개와 플러그인 4,262개를 유지했습니다. 매번 MO2와 게임을 완전히 종료했고, 파일·셰이더·글꼴 캐시는 유지했습니다. 메뉴가 열리고 로딩 화면이 닫힌 뒤 SPS 입력이 준비되기까지 측정했습니다.

| 조건 | MO2 실행부터 메뉴 준비까지 | KID 키워드 분배 평균 |
|---|---:|---:|
| 기존 모드팩 | 163.988초, 169.298초 | 26.107초 |
| 1.0.0 | 122.758초, 126.407초 | 22.106초 |
| 1.1.0 기본 설정 | 93.793초, 95.919초 | 1.828초 |

기존 모드팩과 1.0.0은 A1, B1, B2, A2 순으로 측정했습니다. 1.1.0은 이후에 두 번 연속 측정했고, 실행 직전 CPU 사용률이 16%와 8%로 더 낮았습니다. 1.1.0에서 측정한 평균 94.856초는 이 구성의 결과입니다. 두 선택 모드의 유무와 버전, 동시 실행 프로그램에 따라 달라집니다.

별도 감사 실행에서는 KID의 판정 271,716,103회 중 실제로 통과한 853,169회를 모두 가속 후보에 포함했습니다. HighHeel 키워드 분배 수는 24,607개 중 499개 또는 503개로 기존 팩에서도 관찰된 차이가 남았습니다. 각 장비의 키워드가 완전히 같은지는 검증하지 못했습니다.

1.1.0에서 같은 세이브를 처음 불러오는 데 24.553초와 25.054초가 걸렸습니다. 두 번 모두 화면에서 나침반을 확인하고 저널을 열고 닫았습니다. 인벤토리와 장착 상태, 퀘스트 단계·활성·완료 여부, 플레이어와 난이도, MCM과 SkyUI 스크립트 목록이 기준과 같았습니다. MCM 이름은 대소문자를 구분하지 않았습니다.

이 시험은 DLL과 INI를 MO2 overwrite에 넣어 진행했습니다. 모드 관리자를 통한 ZIP 설치, 빈 캐시 첫 실행, 다른 프로필, 장시간 플레이와 새 저장 후 재로드는 1.1.0에서 확인하지 않았습니다.

## 이전 버전 1.0.0 실측 결과와 한계

한 PC의 한 모드 구성(Skyrim 1.6.1170, SKSE 2.2.8, MO2)에서 순정과 통합판을 A1, B1, B2, A2 순서로 두 번씩 번갈아 실행했습니다. 시간은 MO2 시작부터 메인 메뉴 입력 준비까지입니다.

| 구간 | 순정 평균 | 통합판 평균 | 차이 |
|---|---:|---:|---:|
| MO2 시작 → 메인 메뉴 입력 준비 | 231.333초 | 192.297초 | 39.037초 단축 (16.875%) |
| 게임 시작 → 메인 메뉴 입력 준비 | 208.423초 | 170.244초 | 38.178초 단축 (18.318%) |
| SkyPatcher 처리 | 14.582초 | 2.851초 | 11.731초 단축 (80.451%) |

회차별 MO2 시작 → 입력 준비: 순정 A1 239.293초, A2 223.374초 / 통합판 B1 192.027초, B2 192.566초.

- **배경 부하가 컸습니다.** 실행 전과 준비 후에 3초씩 잰 값으로, 다른 작업의 Python 프로세스 8개가 논리 코어 16개 중 약 8.4~9.6개를 썼습니다. 실행 직전 CPU 사용률은 조건 평균 순정 96.5%, 통합판 90.5%였습니다. 부하가 적은 PC의 절대 시간은 이 표와 다릅니다.
- 같은 PC에서 다른 시각에 따로 잰 단독 DLL 10종은 순정 147.608초에서 117.031초로 20.715% 줄었습니다. 그 시험의 실행 직전 CPU 사용률 평균은 단독 10종 13%, 순정 47%로 34%p 차이가 났습니다. 순정 쪽이 더 바쁜 상태였으므로 20.715%에는 부하 차이도 섞여 있을 수 있습니다. 통합판 단축률 16.875%와의 차이가 통합 때문인지 부하 때문인지는 가리지 못했습니다.
- SkyPatcher 처리 단축은 SkyPatcherForms가 켜지는 SkyPatcher 빌드에서 잰 값입니다. 다른 빌드에서는 이 부분이 줄지 않습니다.
- 조건마다 2회씩이라 통계 검정은 하지 않았습니다. D3D·폰트 캐시가 이미 만들어진 상태에서 쟀고, 모듈별 기여는 나누지 않았습니다.
- 표본 4회에서 크래시와 준비 시간 초과는 0건입니다. 통합판 두 회차 모두 10개 모듈이 켜졌고 경고·오류 줄이 없었습니다. 표본과 별도로, 순정 첫 시도 1회는 시험 도구의 대기 한도(게임 연결 후 180초)가 메인 메뉴 전에 끝나 종료 명령(`qqq`)으로 끝냈습니다. 이 명령을 보낼 때는 아직 로딩 화면이었고, 게임은 멈추지 않고 그 뒤 로딩 화면을 마쳤습니다. 순정 첫 회차는 이 시도가 끝난 뒤 다시 쟀습니다.
- 메인 메뉴 직후 첫 세이브 로드는 통합판 B1 49.699초, 같은 시점의 순정 A2 36.675초였습니다. 표본이 하나라 약 13초 차이의 원인은 정하지 못했습니다.
- 세이브 왕복: 통합판으로 세이브를 불러와 저장, 재로드, `coc WhiterunOrigin` 이동까지 마쳤습니다. 플레이어 능력치, 인벤토리 248개, 퀘스트 127개, SkyUI 스크립트 12개가 순정 기준선과 같았고 SKSE 코세이브의 플러그인 43개가 모두 남았습니다. MCM 스크립트 109개는 이름 하나의 대소문자만 달랐습니다. 활성 효과 수는 시점에 따라 달라 같은 세션의 순정 실행과 비교했고, 저장 전 378개로 같았습니다.
- 시험에서는 DLL과 INI를 MO2 overwrite에 직접 넣었습니다. 이 ZIP을 MO2나 Vortex로 설치한 상태의 게임 실행은 따로 확인하지 않았습니다.
- 빈 캐시 첫 실행, 재부팅 직후 콜드 캐시, 다른 PC와 모드 구성, 장시간 플레이는 확인하지 않았습니다.

## 라이선스

이 DLL은 다음 라이브러리를 정적 링크합니다. 각 라이선스 전문과 확인 근거는 `THIRD_PARTY_NOTICES.txt`에 있습니다.

- CommonLibSSE-NG v12.1.0: GPL-3.0-or-later WITH Modding Exception AND GPL-3.0 Linking Exception (with Corresponding Source). 이 라이브러리의 `src/SKSE/Trampoline.cpp` 사본 하나를 빌드할 때 고쳐서 함께 링크합니다. 고친 내용과 Corresponding Source 범위는 `THIRD_PARTY_NOTICES.txt` 1항에 있습니다.
- MinHook v1.3.4 (Hacker Disassembler Engine 64 포함): BSD-2-Clause
- spdlog v1.16.0: MIT
