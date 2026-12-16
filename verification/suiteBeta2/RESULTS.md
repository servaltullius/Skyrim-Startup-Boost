# ActiveStartupSuite 1.2.0 Beta 2 · AE 1.6.1170 · 2026-12-16

**로컬 RC 검증 Go, 넥서스 공개 배포 No-Go.** 메뉴는 두 쌍 모두 빨라졌고 FCL 첫 생성과 OAR 종료 검증을 통과했다. 첫 로드는 두 쌍 모두 길어졌다. 패키지 고지에서 요구하는 대응 소스 제공 준비가 끝나지 않았다. 단일 환경의 단기 시험으로 공개 배포나 전체 설치의 바이트 단위 원복을 확정하지 않는다.

[ZIP 검증 영수증](package.json)과 [6회 비교](comparison.json)가 이 빌드의 기준이다. `G:\skyrim-build\SkyrimStartup\dist\ActiveStartupSuite-AE1170-v1.2.0-beta.2-9D0814117C.zip`은 417,177바이트이며 SHA-256은 `9D0814117C402FFD3997C2AB63D278EA9E45BFBD5AEE93E6C08937A77A4FDDB0`이다. ZIP에는 Data 기준 SKSE/Plugins의 DLL·INI와 Docs/ActiveStartupSuite의 README·고지·매니페스트만 들어 있다. 동일 DLL·INI에서 재조립한 ZIP의 바이트 일치와 재컴파일 재현성은 다른 검증이다.

## 빌드와 패키지

깨끗한 `2d7b3cacbf0bd8be25f4bb347ec64879600f64bd`에서 시작했다. Beta 1의 13개 모듈 위에 KidTrial, OarBatch, FclCompletion을 추가했다. [기본 INI](../../startup/suite/Beta2.ini)는 16종을 켜고 Audit, AuditFileAttributes 및 VerifyEnd를 끈다. OarBatch는 OarProjects가 성공했을 때만 설치된다. INI가 없거나 이전 INI에서 새 섹션이 빠져도 새 기능은 기본 활성화된다. [설치와 비활성화·복구](../../startup/suite/docs/Beta2.md)를 참조한다.

`1.2.0.2`는 CastTrial, `1.2.0.6`은 Beta 1, `1.2.1.5`는 EngineTrial이 사용한다. 네 번째 자리는 4비트다. 새 SKSE 버전 `1.2.1.6`의 패킹 값이 직전 값보다 1 큰지 컴파일 시 검사했다. `-Beta2`는 기존 실험 스위치와 함께 선택할 수 없다. KID의 기존 조회 구현과 38개 스텁을 재사용한다. 독립 QueryTrial 설정, Phase 3, SourceTrial, Ahead, Wheeler, OverlapStudy, RootTrial, AttrTrial, EngineTrial, GlobalLocations, MasterSize 및 Optional USVFS는 포함하지 않는다.

MSVC 14.44 개발 셸은 기존 라이브러리의 `__std_regex_transform_primary_char` 참조를 링크하지 못했다. 기존 native의 xmake 기록과 같은 14.50.35717 x64 개발 셸에서 다음 명령으로 빌드했다. 원본 라이브러리는 변경하지 않았다.

```powershell
$root = 'G:\skyrim-build\SkyrimStartup'
pwsh -NoProfile -File startup\trace\build-msvc.ps1 -ActiveStartupSuite -TestStartupSuite -Beta2 -BuildRoot "$root\beta2" -PrebuiltLibDir "$root\native\windows\x64\releasedbg"
$out = "$root\beta2\SkyrimStartup\native\windows\x64\releasedbg"
dumpbin /unwindinfo "$out\ActiveStartupSuite.KidLoops.obj"
dumpbin /exports "$out\ActiveStartupSuite.dll"
llvm-pdbutil dump -summary -modules "$out\ActiveStartupSuite.pdb"
```

- C++ 검사에서 모듈 16개 단독 전환, 전체 끄기, KidIndex·OarProjects·신규 3종의 32조합, 신규 3종의 8조합, VerifyEnd 오류 검출, KID 38개 콜백과 19개 2프레임 unwind, OAR 10,000회 비교 및 FCL 조건 검사를 통과했다. `dumpbin /unwindinfo`의 KID 함수 표는 38개다.
- x64 DLL 973,312바이트의 SHA-256은 `A9C031FA4F7F9F32D3C90F73F7F833BF525B9EDDD955137BFE6F4ABCC5CFD6E9`이다. INI 971바이트는 `49D232FD9EDC3E04052A284FB686E2EF223ABD382861B31D9B2FF7D64DD96AB2`이다. export는 SKSEPlugin_Load, SKSEPlugin_Query, SKSEPlugin_Version 3개다. 금지 문자열과 빌드 절대 경로를 검사했다.
- 같은 출력 디렉터리의 PDB SHA-256은 `5E8C8115A80C48CAB6BC24F8E94690EF7C291AEEC8090B0D16C0EF23B826CA98`이다. DLL의 CodeView와 PDB GUID가 `6B42E113-9807-4EC1-AB69-673307D93E4D`, Age가 2로 일치한다.
- Beta 1 ZIP과 SHA-256이 같은 빌드의 PDB와 비교했다. 추가 객체는 KidLoops, SuiteFcl, SuiteQueries 및 CommonLib의 TESObjectBOOK.cpp뿐이다. Beta 2에서 CommonLibSSE-NG 43개 객체(HDE64 포함), spdlog 4개, MinHook buffer·hook·trampoline 3개를 확인했다. DirectXTK.lib에서 링크된 객체는 없다. 새 라이브러리는 없어 [기존 라이선스](../../startup/suite/docs/licenses/) 5개를 그대로 검증했다. Beta 2용 THIRD_PARTY_NOTICES.txt에 링크일과 KidLoops.asm을 반영했다.

## 실게임 절차

`TKL - MUNG ADDON - SPS Test` 프로필에서 매회 공용 잠금을 직접 획득했다. 모든 실행은 원본 alpha.9 USVFS 4개와 기존 MO2, Root Builder, KID, OAR, FCL DLL 및 FCL INI를 사용했다. 가상 Data 루트의 `overwrite\SKSE\Plugins`에 DLL·INI만 임시 배치했다. 세이브·스크린샷·프로필 및 보호 모드의 사전 지문을 대조하고 여유 커밋 45 GiB 이상, 3초 배경 CPU 2코어 이하에서 MO2를 시작했다. 이전 프로세스가 없음을 확인하고 매회 DevBench의 MO2·게임 PID와 생성 시각을 검사했다.

메뉴는 MO2 생성부터 Loading Menu 종료, Main Menu 및 SPS 입력 준비까지다. 입력과 데이터 경계는 FCL 원본의 kInputLoaded 및 kDataLoaded 시각이다. 수신 합계는 SKSE가 각 플러그인에 데이터 알림을 전달하는 관측 구간의 합이다. 메뉴에 이미 포함되며 내부 타이머와 중복 합산하지 않는다. 첫 로드는 별도 요청부터 HUD 준비까지다. 이후 35초간 관찰하고 저널 열기·닫기 후 저장 없이 `qqq`로 종료했다. 매회 Root Builder 정리, 휴지통 회수, 스냅샷 복원과 잠금 해제를 확인했다.

### 시험 A · 빈 캐시와 Save120

첫 사전 검사에서 Stock Game에도 캐시가 있어 게임을 실행하지 않고 잠금을 해제했다. 다시 잠근 뒤 양쪽 CellOffsets를 파일별로 해시하고 별도 사본을 검증해 등록했다. 두 원본 폴더를 모두 격리한 상태로 1회 기동했다. 아래 해시는 상대 경로와 각 파일의 SHA-256을 정렬한 JSON의 SHA-256이다.

| 경로 | 파일 수 | 전후 일치한 목록 해시 |
|---|---:|---|
| overwrite/CellOffsets | 2,428 | `fc289d33e3dbf27e663fbe2d77a3dd8abfe22e97a2145c36c6737ffbbb90ffeb` |
| Stock Game/Data/CellOffsets | 1,785 | `bb76c21431dfbdfb714cfc3c3786fdd50729050a5e12c056eecbc1e468256316` |

FCL 1.7.2의 progress-window=true 상태에서 1,264/1,264개 파일, 126개 월드스페이스, 15개 스레드로 15,481ms에 생성했다. 신규 1,889건, 적중 0건, 빈 월드 435건이다. 생성된 .fco 2,324개는 기존 가상 경로별 파일과 SHA-256이 모두 같았다. 새 폴더를 휴지통으로 보낸 뒤 격리 원본을 되돌렸다. 검증 불일치 9건과 경고 10건의 내용은 기존 기준과 같았으며 identity-failed·scan-failed는 0이다.

`FCL_DONE skipped=1 polls=1 joined=1 disable=0`과 이후 메뉴 입력 준비를 확인했다. [기존 제어 흐름 검증](../suitePhase3/RESULTS.md)의 원본 창 파괴와 `_Thrd_join` 정상 반환 뒤 핸들·스레드 ID가 모두 초기화된 시점에 기록하는 값이다. OS 창·핸들 전수 추적이나 API 호출을 직접 계측한 결과는 아니다. 메뉴 109.347초, 첫 로드 20.060초였다. 이 실행은 ABBA에 섞지 않았다.

### 시험 B · VerifyEnd와 TN_autotest_base

배포 DLL과 배포 INI의 VerifyEnd 한 값만 1로 바꾼 조합으로 1회 기동했다. 두 프로젝트에서 각각 목록 1,054/2,103개, 행 21,496/43,560개, 동순위 1,204/2,609건을 확인했다. 65,056행의 순서·플래그 불일치와 무효 목록은 모두 0이다. KID 5,786행이 기존 기준과 일치했다. FCL 적중 1,889건, 신규 0건, 검증 불일치 9건과 경고 내용도 기존 기준과 일치했다. 야외 월드 지문 차이는 없었다. 야외에서는 전투 0회였지만 36개 표본마다 적대 액터 8명이 있었다. 아래 실내 4회와 구분한다. 이때 Python 회귀 검사도 진행했으므로 성능 비교에 포함하지 않았다.

### 시험 C · 드래곤스리치 Save120 정식 ABBA

A는 기존 `83110D20AA` ZIP에서 꺼낸 Beta 1 원본 DLL `B7C055FD…`와 INI `A4220A5C…`다. B는 최종 Beta 2 DLL·INI다. 3초 배경 CPU만 코어 수이고 나머지는 초다. 표는 소수 셋째 자리로 반올림했다.

| 순서 | CPU | MO2→게임 | 게임→입력 | 입력→데이터 | 데이터→메뉴 | 메뉴 합계 | KID | OAR | FCL | 수신 합계 | 첫 로드 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | 0.42 | 16.169 | 17.250 | 26.530 | 28.584 | 88.533 | 4.797 | 4.904 | 0.947 | 10.648 | 17.363 |
| B1 | 0.45 | 15.646 | 17.518 | 26.378 | 24.264 | 83.806 | 2.108 | 4.015 | 0.328 | 6.451 | 18.712 |
| B2 | 0.52 | 15.112 | 16.764 | 25.714 | 24.623 | 82.213 | 2.222 | 4.001 | 0.319 | 6.542 | 17.589 |
| A2 | 1.01 | 15.369 | 16.818 | 25.486 | 28.072 | 85.745 | 4.834 | 4.620 | 0.939 | 10.393 | 17.058 |

- 메뉴 평균은 87.139 → 83.0095초로 4.1295초(4.74%) 단축됐다. 첫 쌍은 4.727초, 역순 쌍은 3.532초 단축됐다. DLL이 동작하기 전 MO2→게임의 평균 차이 0.390초를 제외하면 게임→메뉴는 3.7395초 단축됐다. 데이터→메뉴는 평균 3.8844초 단축됐다. 60초 목표까지는 23.0095초가 남는다.
- 세 수신 구간 평균은 10.520474 → 6.496444초로 4.024030초(38.25%) 단축됐다. KID 2.650182초, OAR 0.754291초, FCL 0.619558초 차이다. 개별 모듈의 단독 효과를 분리한 시험은 아니다.
- 첫 로드 평균은 17.2105 → 18.1505초로 0.940초(5.46%) 늘었다. 쌍별 +1.349초와 +0.531초다. FCL 원본 kPreLoadGame→kPostLoadGame도 순서대로 16.809, 18.155, 16.707, 16.458초로 평균 0.7975초 늘었다. HUD 준비 판정 지연만으로 설명되지 않는다. 메뉴와 첫 로드의 단순 합은 평균 104.3495 → 101.1600초다. 조건별 2회라 첫 로드 변화의 원인과 지속성은 미확정이다. 공개 전 같은 실내 역순 반복과 신규 3종의 개별 해제 대조가 필요하다.
- 모두 35초간 36개 관찰 표본에서 전투·적대 액터·메시지 창이 없었다. 네 실행과 시험 A의 인벤토리·퀘스트·MCM·SkyUI·플레이어·난이도 지문이 6/6 일치했다. 저널 열기와 닫기, 무저장 종료를 확인했다. 관찰 사이의 순간적인 상태와 월드 전체를 보증하지 않는다.
- KID 분배는 정식 네 실행과 Verify 모두 5,786행이 같은 기준에 일치했다. HighHeel은 정식과 Verify에서 499개, 빈 캐시 시험에서 503개로 [기존 두 기준](../suitePhase3/RESULTS.md)의 차이를 재현했다. OAR 프로젝트 구성·플래그 및 경고·오류 집계는 같았으나 입력 순서 지문은 매회 달랐다. 순서·플래그를 위치별로 대조한 실행은 Verify 1회다. 실내 4회에서 VerifyEnd를 켜지 않았다.

## 복구와 검증 한계

6회 모두 보호 대상 지문 `E736AE8F5A5B77AE3C430D1D3231B2CE1FCE1BC9A08DDF10CF8539A1CDFB61A0`이 일치했다. 세이브 관련 파일 355개와 스크린샷 288장, 보호 모드 제공자, 원본 USVFS 4개, MO2 실행 파일과 Root Builder, D3D·폰트·양쪽 FCL 캐시를 확인했다. ModOrganizer.ini는 실행 카운터만 1 늘었는지 검사하고 원래 바이트와 수정 시각으로 복원했다. SimpleIME 설정은 내용 일치 후 시각을 복원했다. 회수한 임시 DLL·INI는 총 12개다. 새 크래시 기록 0건, 잠금 해제와 관련 프로세스 0개를 확인했다.

확장 감사는 `G:\skyrim-build\SkyrimStartup\beta2`의 `before.jsonl.gz`, `rotation.json`, `log-plan.json`, `audit.json`에 있다. mods·overwrite·시험 프로필의 경로·크기·수정 시각을 비교했다. 게임이 순환 교체한 nr_fg 원본 로그 6개는 별도 공용 잠금과 변경 등록 후 사전 사본에서 복원했다. 새 로그 6개는 new-logs에 보관했고 모두 해시를 대조했다. 최종 파일 추가·누락은 0개다. 기존 92개 파일에 시각 또는 크기 변화가 남았고, 그중 29개는 크기도 달라졌다. 아래 파일들의 원본 전체 바이트를 사전 보관하지 않았으므로 같은 크기만으로 내용 일치를 단정하지 않는다. SKSE 원본 로그 디렉터리와 MO2 자체 실행 로그 등 이 세 경로 밖의 통상적인 기록도 갱신되며 이 92개에 포함되지 않는다.

- mods 53개는 `ActorLimitFix.log`, `AnimationLedgeBlockNG.ini`, `AutoSneakBugFix.ini`, `BarterLimitFix.log`, `BugFixesSSE.log`, `CastingBar.ini`, `CompareEquipmentNG.ini`, `CompareEquipmentNG_translation.ini`, `CrashLogger.ini`, `DescriptionFramework.ini`, `DialogueMovementEnabler.ini`, `DualWieldParryingNG.ini`, `EnemiesRespectEncounterZones.ini`, `MuFacialExpressionExtended.log`, `MuImpactFramework.log`, `MuJointFix.log`, `MuSkeletonEditor.log`, `NPCSpellVariance.ini`, `NPCWaterAIFix.log`, `OverlayFix.ini`, `OxygenMeter2.ini`, `PGLite_Variants.json`, `PapyrusTweaks.ini`, `PreSSEDisplayTweaks.ini`, `RaceSwapper.ini`, `SSEDisplayTweaks.ini`, `SSEDisplayTweaks_Custom.ini`, `ScrambledBugs.log`, `ScriptEffectArchetypeCrashFix.log`, `SkyrimUpscaler.ini`, `SmartTargetingNPC.ini`, `SwiftPotionNG.ini`, `Trails.log`, `UltimateNPCDodging.ini`, `VendorRespawnFix.log`, `configs.xml`, `po3_ClassicParalysis.ini`, `po3_ConsolePlusPlus.ini`, `po3_CopyPasteInMenus.ini`, `po3_DynamicLocationNamePopups.ini`, `po3_EnhancedDeathCamera.ini`, `po3_EnhancedInvisibility.ini`, `po3_EnhancedReanimation.ini`, `po3_EssentialFavorites.ini`, `po3_ItemEquipRestrictor.ini`, `po3_MagicSneakAttacks.ini`, `po3_NameThoseAshpiles.ini`, `po3_SavageOffspring.ini`, `po3_SaveUnbaker.ini`, `po3_SimpleActivateSKSE.ini`, `po3_SimpleOffenceSuppression.ini`, `po3_SpellPerkItemDistributor.ini`, `po3_Tweaks.ini`이다.
- overwrite 33개는 `82.pso`, `82.vso`, `HeelsFix.json`, `Info.ini`, `SkyrimDiagHelper.log`, `SkyrimDiag_LoadStats.json`, `SkyrimDiag_Preflight.json`, `file__0.localstorage-shm`, `loaded_saves.json`, `mcp-bridge.json`, `prisma_panel_layout.json`, `runtime.json`, `user_settings.json`, `SkyrimDiagHelper.previous.log`와 `SkyrimDiagHelper.previous.2.log`부터 `SkyrimDiagHelper.previous.20.log`까지이다.
- 시험 프로필 6개는 `initweaks.ini`, `loadorder.txt`, `lockedorder.txt`, `modlist.txt`, `plugins.txt`, `settings.ini`이다.

## 재현

원본 로그는 `.local/suiteBeta2{Cold,Verify,A1,B1,B2,A2}/B1/logs`에 실행별 7종씩 보관한다. skse64.log는 DPAPI CurrentUser 암호문만 남겼다. 나머지는 ActiveStartupSuite, LoadAccel, Modex, po3_KeywordItemDistributor, OpenAnimationReplacer, FasterCellLookup이다. 재생에는 같은 사용자 환경의 개인 보관본과 기존 suiteQueryRef1·2, suiteH1IndoorRef가 필요하다. 비교 JSON에는 세이브명 대신 실내 별칭과 집계·해시를 기록했다.

```powershell
python -B -X utf8 startup/suite/package_suite.py --beta2 build
python -B -X utf8 startup/suite/package_suite.py --beta1 verify
python -B -X utf8 startup/suite/package_suite.py --beta2 verify
python -B -X utf8 -m startup.suite.compare_beta2 --replay
python -B -X utf8 -m unittest discover -s tests -p "test_*.py"
```

전체 Python 704개와 1.1.0·Beta 1·Beta 2 ZIP 검증을 통과했다. 회수용 시험 폴더가 길어 기존 200자 제한에 걸린 초기 실행과 프로젝트 안쪽 임시 폴더 정리 오류는 시험 경로와 회수 범위를 바로잡아 해결했다. 기존 길이 검사를 유지했다. 이번 실행은 빌드 루트의 tests.ps1에서 임시 파일을 모아 PowerShell 휴지통 방식으로 회수했다. `--replay`는 6회의 42개 로그와 설정, 복구 자료에서 각 live.json과 comparison.json을 재생해 바이트 일치를 확인한다. 원본 1.1.0·Beta 1·Optional 2B ZIP, Beta1.ini, Beta1.md, verification/suiteBeta1의 모든 파일은 시작 전후 해시가 일치한다. 커밋·푸시·게시 및 사용자 설치 교체는 하지 않았다.
