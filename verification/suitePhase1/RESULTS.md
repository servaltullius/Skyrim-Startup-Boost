# ActiveStartupSuite Phase 1 패키지와 검증 기록

**최종 패키지**: [`ActiveStartupSuite-AE1170-v1.0.0-0D073A2EB2.zip`](../../dist/ActiveStartupSuite-AE1170-v1.0.0-0D073A2EB2.zip) · 360,050바이트 · SHA-256 `0D073A2EB2B9AAAA78CF60F29DA6B1EBE9B7DC1FF464D0937D53E544D27BA03F` · 영수증 [`package.json`](package.json) (측정)

| 엔트리 (Data 루트 기준) | 크기 | SHA-256 |
|---|---:|---|
| `Docs/ActiveStartupSuite/README.md` | 15,874 | `FA5A6CCEC6B81829D5727FA8F9C8DD7A223CA623CF89BBAE46AEA142FA91E9B3` |
| `Docs/ActiveStartupSuite/THIRD_PARTY_NOTICES.txt` | 49,514 | `ADA1283C94FA74218BD011A6046D8460D0E388D366F61C7B5522F8F24853EFDF` |
| `Docs/ActiveStartupSuite/manifest.json` | 848 | `727354FDEF92259BE973D65406F5A2A2187E3D2BB5E50271B50AADDB60104D08` |
| `SKSE/Plugins/ActiveStartupSuite.dll` | 852,992 | `6A40FC8AC168BE149ECE3B06E5E5472E8D862D25DC36FD21EED6FC1928117D95` |
| `SKSE/Plugins/ActiveStartupSuite.ini` | 658 | `ADF84493E6A2043D9F7D463F0B7D9FA9423613881A27AFC3FEB5011F67EA86FA` |

- `python -X utf8 startup/suite/package_suite.py build`를 두 번 실행했습니다. 한 번은 같은 `dist`에, 한 번은 임시 폴더에 만들었고 ZIP 바이트와 영수증이 모두 같았습니다. `verify`는 PASS입니다(측정).
- 모든 엔트리는 deflate 9, 시각 2026-12-15 00:00:00, `create_system=0`, `external_attr=0x20`(MS-DOS 보관 속성)이고 확장 필드와 주석이 없습니다. 첫 로컬 헤더는 오프셋 0에 있고, 레코드가 빈틈 없이 이어지며, 끝 레코드가 마지막 22바이트입니다(측정). `verify`는 이 배치와 README·고지 바이트 일치, 정규 `manifest.json` 바이트 일치까지 검사합니다.
- `verify`는 파일 크기(8 MiB 이하)를 읽기 전에 확인하고, 중앙 디렉터리 크기가 레코드 크기 합(46바이트+이름)과 같아야 하며(ZIP64 끝 레코드·로케이터 삽입 차단), 로컬 헤더 시각이 중앙 디렉터리와 같아야 합니다. 엔트리 데이터는 `zipfile`로 읽지 않고, 로컬 헤더 바로 뒤의 압축 구간(엔트리당 4 MiB 이하)을 `zlib.decompressobj(-15)`로 선언 크기+1바이트까지만 풀어 길이, 스트림 종료, 종료 뒤 남은 바이트 0, CRC를 모두 확인합니다.
- 7-Zip, Windows `tar.exe`(libarchive), `Expand-Archive`로 풀면 셋 다 위 5개 파일이 나오고 크기와 해시가 표와 같습니다(측정).
- 이전 패키지 `ActiveStartupSuite-AE1170-v1.0.0-28869CB722.zip`(359,732바이트)은 README의 `A1-timeout1` 문구와 고지의 수정 내역·Corresponding Source 목록이 바뀌어 대체됐고 `SendToRecycleBin`으로 휴지통에 옮겼습니다. 그 전 `BED4B6345A`(358,576바이트)는 앞선 회차에 휴지통으로 옮겼습니다. DLL·INI는 그대로입니다.

## 1. 패키지에 넣은 바이너리

| 파일 | 크기 | SHA-256 | 출처 |
|---|---:|---|---|
| `ActiveStartupSuite.dll` | 852,992 | `6A40FC8AC168BE149ECE3B06E5E5472E8D862D25DC36FD21EED6FC1928117D95` | `G:\skyrim-build\SkyrimStartup\native\windows\x64\releasedbg` |
| `ActiveStartupSuite.ini` | 658 | `ADF84493E6A2043D9F7D463F0B7D9FA9423613881A27AFC3FEB5011F67EA86FA` | 같은 폴더. `startup/suite/ActiveStartupSuite.ini`와 바이트 동일 |

- 두 해시는 실게임 시험 보고서(`.local/suitePhase1Trial/REPORT.md` 5~6행)의 값과 같습니다(측정). 패키징 과정은 바이너리를 다시 빌드하지 않고 읽기만 합니다.
- 소스 최종 수정은 2026-12-15 06:22:38이고, 최종 DLL은 06:31:07에 링크됐습니다. 구현 워커 2회차 기록의 DLL 해시 `093099D8…`과 다른 것은 그 뒤 06:29~06:32에 6종 MSVC 빌드를 다시 돌렸기 때문입니다(파일 시각 측정). 소스가 그 사이 바뀌지 않았으므로 링크 산출물 자체의 차이로 봅니다(추론).
- 순수 Python PE 파서로 읽은 export는 `SKSEPlugin_Load`, `SKSEPlugin_Query`, `SKSEPlugin_Version` 3개이며 2회차 기록의 `dumpbin /exports` 출력과 같습니다(측정).
- `.fast`, `.audit`, `StartupScan`은 DLL·INI에서 ASCII와 UTF-16LE, 대소문자 무시로 모두 0건입니다(측정).

## 2. 빌드·테스트

| 항목 | 결과 | 근거 |
|---|---|---|
| `ActiveStartupSuite.Tests.exe` | 14개 검사 PASS | 최종 빌드 회차 실행 파일을 복사해 이 세션에서 재실행(측정) |
| `StartupVMSync.Tests.exe` | 10/10 PASS | 같음 |
| `StartupFontCache.Tests.exe` | PASS | 같음 |
| `StartupD3DCache.Tests.exe` cold·hot | 둘 다 OK | 같음 |
| `ActiveToolhelpFast.Tests.exe` | 11/11 PASS | 같음 |
| `OptionalStorageTest.exe` | 할당 실패 4,800회 무종료, 경로·범위 검사 4,800건 PASS | 같음 |
| 재실행 뒤 DLL·INI 해시 | 변화 없음 | 같음 |
| Python `test_build_root`·`test_beta1_common`·`test_clients_d3d` | 46/46 PASS | 이 세션에서 실행(측정) |
| Python `test_suite_package` | 49/49 PASS, 스킵 0 | 이 세션에서 실행(측정). PE export 표·forwarder·패딩 RVA, ZIP 선행·후행 바이트·주석·속성·확장 필드, 손상 deflate, 크기 상한, 문서 변조 후 manifest 재계산, `schema: true` 거부에 더해 1 GiB 출력 스트림을 1 MiB로 위조한 엔트리(출력 1 MiB+1바이트에서 중단), deflate 종료 뒤 후행 바이트·미종료 스트림·크기·CRC 불일치, ZIP64 레코드 삽입, 로컬 헤더 시각, 압축 크기 상한, 8 MiB 초과 파일, `size: 658.0`·`size: true`(1바이트 INI), JSON 파서 예외, 임시 파일 정리 실패 시 원래 예외 유지 포함 |

VMSync·FontCache·D3DCache·ToolhelpFast 테스트는 각 단독 DLL 빌드에서 `$compile` 플래그로 컴파일되어 `STARTUP_SUITE_MODULE`이 정의되지 않은 단독판 코드 경로를 검사합니다(`build-msvc.ps1` 391~445행. 이 매크로는 450행 통합판 모듈 컴파일에만 추가).

MSVC 테스트 실행 파일 6종은 06:29~06:32 빌드 회차에서 최종 DLL과 함께 만들어졌습니다. 빌드 스크립트는 다시 돌리지 않았습니다. 다시 돌리면 DLL이 새로 링크되기 때문입니다.

## 3. 코드 교차검증 이력

| 단계 | 검토자 | 내용 | 근거 |
|---|---|---|---|
| 설계 | Astra | 설계 교차검토 지적 7건을 1회차 구현에 반영 | 구현 워커 1회차 결과 3행 |
| Round 1 | Astra + Neon | Astra #1·#2·#4·#5, 의심 #1·#3, 미연결 #6과 Neon #1, 8건을 2회차에서 반영 | 구현 워커 2회차 결과 2절 |
| Round 2 | Neon + Opus 5.5 | 2회차 변경 검토 | 지휘 브리프 기재. 이 세션에서 원기록은 확인하지 못함 |
| Round 2 Astra 델타 | 미수행 | GPT 주간 한도 소진 | `GPT_QUOTA=week 0%(12-19 13:37)`, 12-15 07:36 조회(이 세션 측정) |
| 패키저 | Opus 5.5(`xhigh`) + Neon 동시 | `package_suite.py`·테스트·README·고지 검토 | Opus 5.5(`xhigh`) + Neon 동시 교차검증 → 높음 2·중간 7·낮음 12건 수정 반영. 건수는 지휘 브리프 기재, 수정과 재빌드·테스트는 이 세션(측정) |
| 패키저 마감 | Opus 5.5(`xhigh`) + Neon 동시 | 공통 중간 2건(직접 deflate 해제와 ZIP 배치 검사, 고지·문서 사실 보정)과 연결된 낮음 항목 | 지적 내용은 지휘 브리프 기재, 수정과 재빌드·테스트는 이 세션(측정) |

구현 워커는 `gpt-6.3-astra` xhigh, 2회차까지 실행했습니다(워커 메타데이터).

## 4. 실게임 ABBA

`.local/suitePhase1Trial/REPORT.md`와 `summary.json`의 값입니다. 프로필 하나, Skyrim 1.6.1170.0, SKSE 2.2.8, MO2. 시간은 MO2 시작부터 메인 메뉴 입력 준비까지입니다.

| 회차 | 조건 | MO2→준비(초) | 게임→준비(초) | SkyPatcher(초) | 실행 직전 CPU% | 배경 코어(실행 전/준비 후) |
|---|---|---:|---:|---:|---:|---|
| A1 | 순정 | 239.293 | 215.178 | 14.647 | 94 | 9.16 / 8.39 |
| B1 | 통합판 | 192.027 | 171.194 | 3.143 | 82 | 9.29 / 9.26 |
| B2 | 통합판 | 192.566 | 169.295 | 2.558 | 99 | 9.41 / 8.59 |
| A2 | 순정 | 223.374 | 201.667 | 14.517 | 99 | 9.61 / 8.47 |

| 구간 | 순정 평균 | 통합판 평균 | 단축 |
|---|---:|---:|---:|
| MO2→준비 | 231.333 | 192.297 | 39.037초 (16.875%) |
| 게임→준비 | 208.423 | 170.244 | 38.178초 (18.318%) |
| 게임→kInputLoaded | 46.824 | 33.945 | 12.879초 (27.506%) |
| kDataLoaded→준비 | 108.672 | 88.792 | 19.881초 (18.294%) |
| SkyPatcher | 14.582 | 2.851 | 11.731초 (80.451%) |
| KID 분배 | 33.125 | 30.830 | 2.295초 (6.927%) |

- 쌍별 MO2→준비 단축은 A1-B1 47.266초(19.75%), A2-B2 30.808초(13.79%)입니다. 통합판 두 회차와 순정 두 회차의 범위는 겹치지 않았습니다. 조건별 2회라 통계 검정은 하지 않았습니다.
- **배경 부하.** 각 회차의 실행 전과 준비 후에 3초씩 잰 값으로, 다른 프로젝트의 Python 워커 8개가 논리 코어 16개 중 약 8.4~9.6개를 썼습니다. 실행 직전 CPU 사용률 평균은 순정 96.5%, 통합판 90.5%입니다(측정).
- SkyPatcher 단축(80.451%)은 SkyPatcherForms가 켜지는 SkyPatcher 6.4.1 빌드(파일 SHA-256 `8A1CD867…`)에서 잰 값입니다. 다른 빌드에서는 이 모듈이 쉽니다(`StartupForms.cpp:31`, `combo/MatchModule.h:27`).
- **폐기한 시도 `A1-timeout1`.** 하니스 오류 `Timeout before Loading Menu is Closed`(07:09:16)는 하니스 대기 한도(게임 연결 07:06:15 후 180초)가 메인 메뉴 전에 만료된 것이고 게임 정지가 아닙니다. 연결 후 180초 하니스 대기 한도 만료로 `qqq` 종료(로딩 메뉴 종료 후 A1 재측정). `qqq`를 보낸 07:09:19에는 로딩 메뉴가 아직 열려 있었습니다(`A1-timeout1/quit.json` `atMainMenu=false`, 열린 메뉴에 `Loading Menu`). `summary.json` 주석의 "ran at the main menu"는 `quit.json`이 뒷받침하지 않아 쓰지 않습니다. 로딩 메뉴 종료까지 게임 시작 후 236.762초, MO2 시작 후 267.967초였고 준비 판정은 없었으며, 종료 확인은 07:10:11입니다. 실행 직전 CPU 99%, 연결 후(`bgload-during`, 07:06:34) 배경 코어 9.48개. 크래시 0건, RootBuilder 정리 완료, 세이브 변화 0건. 표본에서 뺐습니다.
- 같은 PC에서 다른 시각(04:58~05:11)에 잰 단독 DLL 10종은 순정 147.608초 → 117.031초(20.715% 단축)였습니다. 그 시험의 실행 직전 CPU 평균은 단독 10종 13%, 순정 47%로 34%p 차이가 났습니다(측정). 순정 쪽이 더 바빴으므로 20.715%에는 부하 차이도 섞여 있을 수 있습니다(추론). 통합판 단축률 16.875%와의 차이가 통합 때문인지 부하 때문인지는 이 자료로 가를 수 없습니다(미확정). 두 시험의 절대 초는 비교하지 않습니다.
- D3D·폰트 캐시는 데워진 상태였고 모듈별 시간 기여는 나누지 않았습니다.

## 5. 10개 모듈과 단일 로그

- B1·B2 모두 `SUITE_INIT1 disabled=0 pid=<pid> modules=10 ini_audit=0 extended=1`, `SUITE_DATA1 pid=<pid> menu=1 trampoline=120`(512바이트 중), `SUITE_MENU1 pid=<pid>`가 찍혔고(B1 `pid=58968`, B2 `pid=68264`) 활성 판정 10/10, 경고·오류 줄 0개입니다.
- ChildWalk·SkyPatcherForms·D3DCache·FontCache·VMSync·IniCache의 작업량(호출·적중·건너뜀 수)은 단독판 B1·B2와 같았습니다. 예: D3DCache 118/118 적중, FontCache 글꼴 22/22 적중, VMSync `submitted=completedRun=59187`, `pendingTasks=0`, `timeouts=0`.
- 모듈 소요 시간(ActiveStartup·ChildWalk·SkyPatcherForms·InitWait CPU·D3DCache·FontCache·IniCache)은 단독판 대비 B1·B2 기준 1.23~1.78배(평균 기준 1.29~1.61배)였고, InitWait 벽시계 시간은 1.69~1.74배였습니다(`summary.json` `modules` 측정). 게임→준비 시간 증가(단독 10종 대비 약 1.66배)와 비슷한 규모라 부하 탓으로 봅니다(추론).
- IniCache는 통합판 `Audit=0`이라 결과 지문을 계산하지 않았습니다. 파일별 호출·건너뜀 열은 B1=B2, 통합판=단독판으로 같았습니다. 읽은 값 자체의 동일성은 이 시험으로 증명되지 않습니다.

## 6. 세이브 무결성 (B1 대 순정 기준선 `integrityTrial/A1`)

- 저장, 재로드, `coc WhiterunOrigin`까지 마쳤습니다. 안정화 35초 동안 메시지 상자 0개, 저널(SkyUI) 메뉴 열림 정상입니다.
- 저장 전과 재로드 후 플레이어 능력치, 인벤토리 248개, 퀘스트 127개와 단계, SkyUI `SKI_` 스크립트 12개, 모드 목록이 일치했습니다.
- MCM 스크립트 109개는 `fadeTattoos_mcm`과 `fadetattoos_mcm`의 대소문자만 달랐고 대소문자를 무시하면 일치했습니다.
- SKSE 코세이브의 플러그인 43개가 모두 남았고 완전 파싱됐습니다. 바이트가 같은 플러그인은 39개입니다. 청크 수 차이(NNDI·SKEE·SPID)와 길이 차이(ADEI)는 이전 무결성 시험에서도 같은 플러그인에서 나타났습니다.
- `.ess` 헤더와 플러그인 목록은 정확히 일치했습니다.
- 활성 효과 수는 기준선 A1과 1~14개 달랐지만 같은 세션 순정 A2와 B1의 저장 전 값은 378개로 같았습니다. 시점에 따라 변하는 일시 효과로 봅니다(추론).
- 첫 세이브 로드는 B1 49.699초, 같은 시점의 순정 A2 36.675초였습니다. 표본이 하나라 통합판 영향인지 판정하지 않습니다(미확정).

## 7. 원상복구

- 불변식 스냅숏 전후 일치(SHA-256 `923D283F4D84C9FD1F085916AC0B0516AECD61861C3BCDFFECAC2AA23174FBC9`). MO2 잠금 해제, 실행 중 프로세스 0개.
- 시험에 넣은 DLL·INI와 시험 세이브는 휴지통으로 옮겼습니다. 세이브 폴더 355개 파일의 이름·크기·수정 시각은 전후 동일합니다.
- `ModOrganizer.ini`는 실행 횟수 카운터만 +5(MO2 자체 동작). D3D·폰트 캐시 변경 없음. git 상태 전후 동일.
- 크래시 판정 파일 변화 0건. Tullius CTD 로거와 SKSE의 실행별 로그는 되돌리지 않았습니다.

## 8. 서드파티 라이선스 확인

`startup/trace/build-msvc.ps1`의 `-ActiveStartupSuite` 링크 입력(469~501행)과 릴리스 PDB의 모듈 기록을 대조했습니다(측정).

| 라이브러리 | DLL 포함 여부 | 근거 | 라이선스 |
|---|---|---|---|
| CommonLibSSE-NG v12.1.0 (`8ffc2b7`, 작업 트리 자체는 수정 없음. `src/SKSE/Trampoline.cpp` 사본 1개를 빌드 때 패치해 링크) | 포함 | PDB에 `commonlibsse-ng.lib` 모듈 43개. 링크 입력 `ActiveStartupSuite.Optional.obj`(`build-msvc.ps1` 476~500행). DLL `.rdata` 섹션(파일 오프셋 `0x7CA50`)에 CommonLibSSE-NG `src/REL/Module.cpp`의 정적 문자열 `REL::kLicenseNotice`(`CommonLibSSE-NG unknown (statically linked) is licensed under GPL-3.0-or-later with a Modding Exception. Source: https://github.com/alandtse/CommonLibSSE-NG`)가 포함됨. PE `.rsrc` 버전 리소스 없음(섹션 `.text`·`.rdata`·`.data`·`.pdata`·`.reloc`, 리소스 디렉터리 0) | GPL-3.0-or-later + Modding Exception + GPL-3.0 Linking Exception |
| MinHook v1.3.4 | 포함 | `buffer.c`·`hook.c`·`trampoline.c`를 DLL에 직접 컴파일. `hde64.c`는 CommonLib 라이브러리 안에 컴파일 | BSD-2-Clause (HDE 32/64 포함) |
| spdlog v1.16.0 | 포함 | PDB에 `spdlog.lib` 모듈. `SPDLOG_USE_STD_FORMAT`, `fmt::v` 기호 0건. 링크한 `spdlog.lib`은 xmake 정적 빌드(`std_format`·`wchar` 켬, `wchar_filenames` 끔, 정의 `SPDLOG_COMPILED_LIB`·`SPDLOG_USE_STD_FORMAT`·`SPDLOG_WCHAR_TO_UTF8_SUPPORT`. 설치 폴더 `manifest.txt` 측정) | MIT |
| DirectXTK 24.2.0 | 미포함 | 링크 입력이지만 PDB 모듈 0개 | — |
| DirectXMath 2024.02 | 미포함 | 헤더 전용. 타입 이름만 있고 함수 기호 0건 | — |
| VC++ 런타임 | 동봉 안 함 | `MSVCP140.dll`, `MSVCP140_ATOMIC_WAIT.dll`, `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll`을 시스템에서 로드(`dumpbin /dependents`). 링커 버전 14.50, Rich 헤더 빌드 35721·35722로 MSVC 14.50.35717 도구 집합(Visual Studio 2026). 시험 PC 런타임 14.51.36247(측정). README 요구 사항은 14.50 이상 | — |

- 라이선스 원문은 `startup/suite/docs/licenses/`에 CRLF→LF만 바꿔 넣었고, 패키저가 SHA-256으로 고정합니다. CommonLib 3개와 MinHook 원문은 빌드에 쓴 로컬 트리와 같고, spdlog v1.16.0과 MinHook v1.3.4 원문은 각 업스트림 태그의 파일과 바이트가 같습니다(측정).
- **공개 배포 전 결정이 필요합니다.** CommonLibSSE-NG README는 이 라이브러리를 정적 링크한 플러그인이 GPL-3.0-or-later 또는 호환 라이선스여야 한다고 적고 있습니다(`README.md` 234~238행). Nexus 게시 전에 플러그인 소스를 어떤 라이선스로, 어디에 공개할지 정해야 합니다. 이 패키지는 그 결정을 담고 있지 않습니다.
- **CommonLibSSE-NG 수정본 링크.** `startup/trace/build-msvc.ps1`은 `-ActiveStartupSuite` 빌드 때 `startup/combo/prepare-optional.ps1`을 실행합니다. 이 스크립트는 CommonLibSSE-NG `src/SKSE/Trampoline.cpp`(SHA-256 `2A9F0EDB…`)의 사본을 패치해 `ActiveStartupSuite.Optional.obj`로 컴파일하고, 이 객체가 DLL에 정적 링크됩니다(측정). 사본은 원본과 이렇게 다릅니다. 맨 앞에 `#include "SKSE/Impl/PCH.h"`·`#include "OptionalStorage.h"`와 thread_local 포인터 `startup::bridge::request`를 넣고, 맨 끝에 헬퍼 `startup::bridge::supportsLocalRoute`·`startup::bridge::reserve`를 추가하며, 원본 코드는 `report_and_fail`·`write_5branch` 두 지점을 패치합니다. `Trampoline::create`는 플러그인 자신의 예약(`startup::bridge::reserve`)이 실패했을 때 `report_and_fail` 전에 조기 반환합니다. `write_5branch`는 등록된 목적지(`startup::bridge::LocalRoute`)에 대해 트램펄린을 할당하지 않고 목적지로 바로 분기하는 로컬 경로를 씁니다(`prepare-optional.ps1` 측정). GPL-3.0 §5(a) 수정 고지는 `THIRD_PARTY_NOTICES.txt` 1항에 넣었습니다.
- **공개 배포 전 결정: Corresponding Source 공개(GPL-3.0 §6).** 이 ZIP은 오브젝트 코드만 담습니다. 공개 배포 전에 플러그인 소스(`startup/suite`와 `STARTUP_SUITE_MODULE=1`로 컴파일되는 모듈 소스 10개, 포함 헤더), `startup/trace/build-msvc.ps1`, `startup/BuildRoot.ps1`, `startup/combo/prepare-optional.ps1`, `startup/combo/OptionalStorage.h`, CommonLibSSE-NG v12.1.0 트리, DLL에 직접 컴파일한 MinHook v1.3.4 소스(`buffer.c`·`hook.c`·`trampoline.c`와 헤더), spdlog v1.16.0 소스와 빌드 설정(정적, `SPDLOG_COMPILED_LIB`·`SPDLOG_USE_STD_FORMAT`·`SPDLOG_WCHAR_TO_UTF8_SUPPORT`)을 Corresponding Source로 공개해야 합니다. 공개 위치와 방법은 아직 정하지 않았고, 고지 1항도 "아직 공개하지 않음"이라고 적고 있습니다. 공개하면 고지를 고치고 ZIP을 다시 만들어야 합니다.

## 9. 확인하지 않은 것

- 이 ZIP을 MO2나 Vortex로 설치한 상태의 실게임 실행. 실게임 시험은 DLL·INI를 MO2 overwrite에 직접 넣어 진행했습니다. ZIP 해제 자체는 최종 ZIP(`0D073A2EB2`)으로 7-Zip, Windows `tar.exe`(libarchive), `Expand-Archive`에서 5개 파일과 해시가 같음을 다시 확인했습니다.
- 빈 캐시 첫 실행, 재부팅 직후 콜드 OS 캐시, 다른 PC와 모드 구성, 장시간 플레이.
- 플러그인을 뺀 뒤 통합판으로 만든 세이브를 불러오는 경우.
