# ActiveStartupSuite Phase 2–3 인수인계 문서 (GPT-6.3 Astra 직접 작업용)

- **작성 시각**: 2026-12-15 08:58 KST
- **저장소**: `G:\skyrim project\skyrim fix` (브랜치 `main`, HEAD `051c523580543091e592bde73630c97eb86e2526`, **미커밋 작업 트리 유지 — 사용자가 명시 요청하기 전 `git commit`/`git push` 금지**)
- **공용 네이티브 빌드 출력**: `G:\skyrim-build\SkyrimStartup\native\windows\x64\releasedbg\`
- **실게임 테스트 MO2 환경**: `G:\TAKEALOOK` (프로필 `TKL - MUNG ADDON - SPS Test`, Skyrim AE `1.6.1170.0`, SKSE `2.2.8`, MO2 `2.5.2`, 4,404모드 / 4,262플러그인, 공용 잠금 `G:\TAKEALOOK\TOOLS\mo2-lock.ps1`)
- **사용자 목표 로드맵 (`1부터 순차적으로 가주세요`)**:
  - Nexus Mods 배포 가능한 **MO2/Vortex 1클릭 설치형 단일 통합 SKSE DLL(`ActiveStartupSuite.dll` + `ActiveStartupSuite.ini`)** 구축 (Python/CMD 설치기, SHA 핀닝, USVFS 교체, 서드파티 DLL 재배포 전부 제거)
  - **Phase 1 (완료)**: 자체 작성 C++ 10모듈 단일 통합 + 실게임 ABBA·세이브 무결성 검증 + 표준 MO2/Vortex ZIP 패키징 완료
  - **Phase 2 (다음 착수 대상)**: 동일 단일 DLL에 **① 독자 KID 런타임 가속(~−19.4s), ② CNO 6초 슬립 우회(~−6.0s), ③ 독자 FormPages(~−2~3s)** 내장 (순정 USVFS 기준 목표 ~85~90s)
  - **Phase 3 (후속)**: 동일 단일 DLL에 **AsyncPixelShader / PluginFileMap / DynamicCastCache / LoadAccel·FasterCellLookup 스타일 / 인프로세스 병렬 VFS·OAR 사전스캔 캐시**(사용자 원본 모드 공존 시 자동 양보) 내장 (순정 USVFS 기준 목표 ~55~65s)

---

## 1. Phase 1 완료 현황 및 확정 산출물

### 1-1. 최종 바이너리 및 MO2/Vortex ZIP
| 산출물 | 경로 | 크기 | SHA-256 |
|---|---|---:|---|
| 통합 DLL | `G:\skyrim-build\SkyrimStartup\native\windows\x64\releasedbg\ActiveStartupSuite.dll` | 852,992 B | `6A40FC8AC168BE149ECE3B06E5E5472E8D862D25DC36FD21EED6FC1928117D95` |
| 통합 INI | `G:\skyrim-build\SkyrimStartup\native\windows\x64\releasedbg\ActiveStartupSuite.ini` | 658 B | `ADF84493E6A2043D9F7D463F0B7D9FA9423613881A27AFC3FEB5011F67EA86FA` |
| 표준 MO2 ZIP | `dist/ActiveStartupSuite-AE1170-v1.0.0-0D073A2EB2.zip` | 360,050 B | `0D073A2EB2B9AAAA78CF60F29DA6B1EBE9B7DC1FF464D0937D53E544D27BA03F` |
| ZIP 매니페스트 | ZIP 내부 `Docs/ActiveStartupSuite/manifest.json` | 848 B | `727354FDEF92259BE973D65406F5A2A2187E3D2BB5E50271B50AADDB60104D08` |
| 선행 Beta 1 ZIP (보존) | `dist/SkyrimStartup-AE1170-Beta1-Common-1EF9A84B10.zip` | 8,576,314 B | `1EF9A84B1099117F66D681B57CDC05D803A5894319F7E6D2CE9974F720DD5370` |

- DLL exports (3종): `SKSEPlugin_Load`, `SKSEPlugin_Query`, `SKSEPlugin_Version`
- 금지 문자열(`.fast`, `.audit`, `StartupScan`): DLL·INI에서 0건
- **통합 10개 모듈**: `ActiveStartup`, `ToolhelpFast`, `ChildWalk`, `SkyPatcherForms`, `Placement`, `InitWait`, `D3DCache`, `FontCache`, `VMSync`, `IniCache`

### 1-2. Phase 1 신규·수정 핵심 파일
- **신규 스위트 코어**:
  - `startup/suite/SuiteConfig.h` — Win32 INI 파서(64 KiB 상한, UTF-8 BOM, `FILE_SHARE_READ|WRITE|DELETE`, 엄격 불리언, 깨진 섹션 차단)
  - `startup/suite/SuiteMinHook.h` — 단일 `MH_Initialize()` + 뮤텍스 직렬화 + 대상별 큐잉(`nullptr`/`MH_ALL_HOOKS` 차단) + 부분 실패 롤백 및 `rollbackPending` 격리
  - `startup/suite/SuiteModules.h` — 10개 모듈 진입점 선언, 21개 레거시 DLL 별칭 및 경로/로드 검사
  - `startup/suite/ActiveStartupSuite.cpp` — SKSE 진입점, 마스터 킬스위치(`[General] Enabled=0` 시 0-트램펄린·0-MinHook·0-리스너), 공용 트램펄린 512B(실사용 120B, 용량 `<256` 가드, `InitWait` 8B 실주소 정렬), 공용 `Menu` 싱크 및 `finishMenuModules()`(`MainMenu`/`kPreLoadGame`/`kNewGame` 1회 실행)
  - `startup/suite/ActiveStartupSuite.ini` — 기본 설정(10모듈 전부 `Enabled=1`, `Audit=0`, `IniCache Extended=1`)
  - `startup/suite/package_suite.py` — 결정론적 MO2/Vortex ZIP 빌더·검증기(PE64 EAT/포워더/정렬 검사, `zlib.decompressobj(-15)` 제한 해제·후행 바이트 차단, 문서·매니페스트 바이트 대조)
  - `startup/suite/docs/README.md`, `startup/suite/docs/licenses/*`
- **테스트·검증 기록**:
  - `tests/ActiveStartupSuite.cpp` (호스트 14/14 PASS)
  - `tests/test_suite_package.py` (49/49 PASS; 전체 Python 4모듈 95/95 PASS·스킵 0)
  - `verification/suitePhase1/RESULTS.md`, `verification/suitePhase1/package.json`
  - `.local/suitePhase1Trial/REPORT.md`, `.local/suitePhase1Trial/summary.json` (실게임 원자료)
- **조건부 어댑터(`#ifdef STARTUP_SUITE_MODULE`) 적용 기존 파일 (13개)**:
  - `startup/schedule/ActiveStartup.cpp`, `startup/toolhelp/ActiveToolhelpFast.cpp`, `startup/children/ChildWalk.cpp`, `startup/resolve/StartupForms.cpp`, `startup/schedule/StartupSchedule.cpp`, `startup/wait/StartupWait.cpp`, `startup/shaders/StartupD3DCache.cpp`, `startup/shaders/StartupCompilers.h`, `startup/fonts/FontStore.h`, `startup/fonts/StartupFontCache.cpp`, `startup/vmsync/StartupVMSync.cpp`, `startup/trace/IniTrial.cpp`, `startup/trace/build-msvc.ps1`
  - **중요 불변식**: `#ifndef STARTUP_SUITE_MODULE` 단독 빌드 10종 및 `beta1_common.py`/`clients_d3d.py` 단독 소스 패키지는 `SuiteMinHook.h`·`SuiteModules.h` 의존성 없이 자급자족 유지됨.

### 1-3. 실게임 실측 결과 (`G:\TAKEALOOK` 순정 USVFS, 2파일만 배치)
- **ABBA 4회** (`.local/suitePhase1Trial/REPORT.md`, 크래시 0/4, 타 프로젝트 Python 워커 8개가 전 회차 8.4~9.6코어·CPU 90.5~96.5% 공통 점유):
  - 순정(`A1` 239.293s, `A2` 223.374s): 평균 **231.333s** (`game→ready` 208.423s, SkyPatcher 14.582s)
  - 통합판(`B1` 192.027s, `B2` 192.566s): 평균 **192.297s** (`game→ready` 170.244s, SkyPatcher 2.851s)
  - 단축: **−39.037s (−16.875%)**, `game→ready` **−38.178s (−18.318%)**, SkyPatcher **−11.731s (−80.451%)**
  - 참고(저부하 단독 10종 기준치, `.local/customSkseAbTrial/summary.json`): 순정(CPU 47%) `147.609s` → 단독 10종(CPU 13%) `117.031s` (`−30.578s / −20.72%`).
- **단일 로그(`ActiveStartupSuite.log`) 10/10 모듈 전원 활성**:
  - `SUITE_INIT1 disabled=0 ... modules=10 ini_audit=0 extended=1`
  - `SUITE_DATA1 ... menu=1 trampoline=120` (512B 중 120B)
  - `SUITE_MENU1`, 경고·오류 0줄
  - 단독 10종과 동일 작업량: `ChildWalk` 44,115, `SkyPatcherForms` 75,023(`mismatch=0`), `D3DCache` 118/118, `FontCache` 22/123,927, `VMSync` `submitted=completedRun=59,187`·`pendingTasks=0`·`timeouts=0`, `IniCache` 23/38,916/32,165, `Placement` `workererr=0`, `InitWait` `errors=0`, `ToolhelpFast` `fullMisses=0`.
- **세이브·MCM·SkyUI 무결성 왕복 (B1 vs `integrityTrial/A1` & `A2`)**:
  - `.skse` 43/43, `.ess` 헤더·플러그인 일치, 인벤 248/248, 퀘스트 127/127(단계차 0), MCM 109/109(대소문자 무시 일치), SkyUI 12/12, 팝업 0, `FORMSAVE1 false 75023`, `coc WhiterunOrigin` OK.
- **원상복구 완료**: `mo2-lock` `locked=false`, 불변식 해시 일치, 스크린샷 288장·세이브 355개·`SimpleIME.toml`·`git status` 무변경.

---

## 2. Phase 1 잔여 경미 사항 (Phase 2 빌드 시 함께 정리 권장)
1. **Opus 5.5 Round 2 C++ 리뷰 낮음 1건** (`startup/shaders/StartupCompilers.h:171-173`, `startup/shaders/StartupD3DCache.cpp:52-66`):
   - `setTargets(0, false)`가 `kInputLoaded`와 마지막 `kDataLoaded`에서 모두 실패하면 `armed=true`로 남아 `!result.outstanding && !armed` 조건에 걸려 `draining` 세션이 프로세스 종료까지 해제되지 않음.
   - Phase 2에서 DLL을 다시 빌드할 때 `kDataLoaded`(최종 시도)에서는 `!result.outstanding`이면 `armed`와 무관하게 `draining.reset()`하도록 1줄 정리.
2. **공개 배포 전 라이선스 결정(필수)**:
   - `CommonLibSSE-NG v12.1.0` (`GPL-3.0-or-later + Modding Exception + Linking Exception`) 정적 링크 + `startup/combo/prepare-optional.ps1` 패치본(`ActiveStartupSuite.Optional.obj`) 포함.
   - Nexus 등 외부 공개 전 Corresponding Source(`startup/suite`, 10개 모듈, `startup/BuildRoot.ps1`, `startup/trace/build-msvc.ps1`, `startup/combo/prepare-optional.ps1`, `startup/combo/OptionalStorage.h`, CommonLibSSE-NG, MinHook, spdlog) 공개 저장소·라이선스 결정 필요.

---

## 3. Phase 2 착수 가이드 (바로 참고할 기존 구현·설계 단서)

Phase 1(`117.0s` 저부하 기준)과 Beta 1(`50.7s`) 간 66.3초 격차 중 **서드파티 DLL 재배포 없이 `ActiveStartupSuite.dll` 런타임 훅으로 자체 흡수 가능한 최우선 3개 모듈**이 Phase 2 범위입니다.

### 3-1. 모듈 11: 독자 KID 런타임 가속 (`~−19.4s`, 최우선)
- **목표**: 사용자의 순정 `po3_KeywordItemDistributor.dll`을 교체하지 않고, `SkyPatcherForms`(`StartupForms.cpp`)와 동일한 **모듈 지문 검증 + 런타임 훅 + 안전 양보** 방식으로 KID 키워드 분배 병목(`20.13s → ~0.7s`)을 가속.
- **기존 선행 연구/코드 (반드시 먼저 읽을 것)**:
  - `startup/kid/StartupIndex.h`, `startup/kid/StartupPatterns.h`, `startup/kid/prepare.py`, `startup/kid/compare.py`, `startup/kid/build.ps1`
  - 참고: 기존 `startup/kid/`는 KID 소스를 직접 수정 빌드하던 접근이었음 → **Phase 2에서는 원본 `po3_KeywordItemDistributor.dll`을 수정·재배포하지 않고** `ActiveStartupSuite.dll` 내부에서 지문 확인 후 런타임 훅으로 구현해야 함(또는 지원 버전 지문 불일치 시 무동작 양보).
- **주의사항**:
  - `po3_KeywordItemDistributor.dll` 실제 제공자/버전/바이너리는 `G:\TAKEALOOK`에서 `housecarl` 또는 읽기 전용 검사로 확인.
  - 전용 트램펄린이 필요하면 `StartupForms`처럼 `OptionalStorage.h` / `ActiveStartupSuite.Optional.obj` 패턴 또는 `SuiteMinHook`(타깃별 큐잉) 활용, `kDataLoaded` 이후 안전 종료 경계(KID는 `kDataLoaded`에서 실행 → `ActiveStartupSuite.dll`이 핸들 ~6이므로 `SkyPatcherForms`와 마찬가지로 `kDataLoaded`에서 끄지 말고 `MainMenu`/`kPreLoadGame`/`kNewGame`에서 종료!).

### 3-2. 모듈 12: 독자 CNO 6초 슬립 우회 (`~−6.0s`)
- **목표**: 사용자의 순정 `CompassNavigationOverhaul.dll`이 시작 중 메인/로딩 경로에서 6초 슬립하는 구간을 원본 DLL 교체 없이 `ActiveStartupSuite.dll` 런타임 훅으로 제거.
- **기존 선행 연구/코드**:
  - `startup/compass/README.md`, `startup/compass/prepare.py`, `startup/compass/timing.py`, `startup/compass/build.ps1`
- **주의사항**:
  - CNO의 정확한 버전 지문(SHA-256 + 함수 바이트 해시) 검증 필수, 불일치 시 자동 양보.
  - 슬립 단축 시 CNO 초기화 레이스·HUD 누락이 없는지 실게임에서 HUD/나침반 표시 확인.

### 3-3. 모듈 13: 독자 `FormPages` (`~−2~3s`)
- **목표**: `EngineFixes.dll`을 수정·재배포하지 않고 `TESForm` 해시/FormID 조회 페이지를 자체 가속.
- **기존 선행 연구/코드**:
  - `startup/formpages/Index.h`, `startup/formpages/Original.h`, `startup/formpages/Plugin.h`, `startup/formpages/diagnostics.py`, `startup/formpages/verify.py`
- **주의사항 (핵심 충돌 지점)**:
  - 사용자의 `EngineFixes.toml`에서 `FormCaching = true`가 켜져 있으면 `EngineFixes.dll`이 동일 엔진 지점을 이미 패치함!
  - 따라서 **반드시** ① 대상 바이트 원형 해시 검증(이미 패치됐으면 자동 양보, 덮어쓰기 금지) + ② `EngineFixes` `FormCaching` 활성 여부 감지 및 충돌 시 `skipped_conflict=1` 로그 후 안전 양보 설계 필수.

### 3-4. Phase 3 참고 경로 (Phase 2 완료 후)
- `startup/pixels/` (`StartupPixels.cpp`, `SvgPixels.h`, `README.md`) — 셰이더/픽셀 가속 참고
- `startup/ahead/` (`Ahead.inl`, `WatchIO.h`, `oar.py`, `vfs.py`) — OAR/VFS 사전스캔 참고
- `startup/combo/` (`MatchModule.h`, `OptionalStorage.h`, `prepare-optional.ps1`) — 모듈 지문 대조 및 안전 트램펄린 공용 인프라

---

## 4. 빌드·테스트·패키징 명령 치트시트

### 4-1. MSVC x64 빌드 및 회귀 테스트 (`vcvars64.bat` 로드 후 저장소 루트에서 실행)
```powershell
# 통합 스위트 빌드 + 호스트 테스트 + export 검사
pwsh -NoProfile -File startup/trace/build-msvc.ps1 -ActiveStartupSuite -TestStartupSuite

# 단독 회귀 테스트 5종
pwsh -NoProfile -File startup/trace/build-msvc.ps1 -StartupVMSync -TestVMSync
pwsh -NoProfile -File startup/trace/build-msvc.ps1 -StartupFontCache -TestFontCache
pwsh -NoProfile -File startup/trace/build-msvc.ps1 -StartupD3DCache -TestD3DCache
pwsh -NoProfile -File startup/trace/build-msvc.ps1 -ActiveToolhelpFast -TestToolhelpFast
pwsh -NoProfile -File startup/trace/build-msvc.ps1 -StartupForms -TestOptionalStorage
```
- 참고: 통합 DLL 공용 트램펄린은 현재 `512B`(실사용 `120B`, 여유 `392B`). Phase 2에서 공용 트램펄린을 더 쓰면 `ActiveStartupSuite.cpp`의 `trampolineSize`와 `capacity < 256` 하한을 함께 점검할 것.
- 참고: MSVC 도구 집합은 `14.50` (VS 2026), CommonLibSSE-NG는 `G:\skyrim project\스림 스크립트 개선 모드\lib\commonlibsse-ng` (`/external:I`로 외부 경고만 분리).

### 4-2. 패키징 및 Python 전체 회귀 테스트
```powershell
# 주의: package_suite.py는 현재 Phase 1 DLL/INI 핀 해시를 검사하므로, Phase 2에서 DLL/INI가 바뀌면 버전(1.1.0 등)·핀·문서·라이선스를 함께 갱신
python -X utf8 startup/suite/package_suite.py build
python -X utf8 startup/suite/package_suite.py verify dist/ActiveStartupSuite-AE1170-v1.0.0-0D073A2EB2.zip
python -X utf8 -m unittest tests/test_suite_package.py tests/test_build_root.py tests/test_beta1_common.py tests/test_clients_d3d.py
```

---

## 5. 절대 제약 및 안전 수칙 (유지 필수)
1. **Git**: 사용자가 명시적으로 요청하기 전까지 `git commit`, `git push` 금지. 기존 `Beta 1` 산출물(`dist/SkyrimStartup-AE1170-Beta1-Common-1EF9A84B10.zip`, `startup/kit/beta1_common.py`, `verification/beta1Common/*`) 보존.
2. **삭제**: 파일·폴더 삭제는 반드시 PowerShell `Microsoft.VisualBasic.FileIO.FileSystem::DeleteFile/DeleteDirectory(..., 'OnlyErrorDialogs', 'SendToRecycleBin')` 휴지통 이동만 사용.
3. **게임/MO2 실행 (`G:\TAKEALOOK`)**:
   - 실행·임시 배포 전 `G:\TAKEALOOK\TOOLS\mo2-lock.ps1 acquire` 공용 잠금 필수, 30분 만료 전 `renew`, 종료·복구 후 `release -Restored`.
   - `SkyrimSE.exe` / `ModOrganizer.exe` 실행 중 DLL 배포·교체 절대 금지.
   - 게임 기동은 반드시 호스트 데스크톱(`WinSta0\Default`)에서 `skyrim-devbench` `session.ps1 Start/Probe` + `gameStamp` 소유권 검증으로 수행.
   - 기존 사용자 세이브(`TN_autotest_base` 등), 스크린샷(288장), `SimpleIME.toml`, 실제 사고 크래시 덤프 무변경.
   - 실게임 ABBA 및 세이브 무결성 하니스 참고본: `.local/suitePhase1Trial/` (단일 로그 파싱 + 세이브/MCM/SkyUI 왕복 + 100% 원상복구 검증 완비).
4. **과장·단정 금지**: 직접 읽고 실행한 결과만 사실로 보고하고, 미실행·미관측 런타임 동작은 `미확인`으로 분리.
