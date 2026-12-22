# 통합 본체 인수인계

2026-12-22 KST 기준이다. 이 문서는 12월 15일에 Phase 2 착수 지시서로 시작했다. 당시의 해시, 명령, 제약은 더 이상 맞지 않으므로 새로 썼다. 이전 내용은 `git log -- HANDOFF_PHASE2_ASTRA.md`에서 볼 수 있다. 회차별 근거는 각 단계의 검증 기록에 있다.

## 현재 상태

공개된 최신판은 [1.2.3.6 RC 6 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.6-rc.6) 사전 릴리스다. Steam 1.5.97, 1.6.1170, 1.7.104를 지원한다. RC 5와 RC 6은 설치 도우미만 바꿨고 본체는 RC 4와 같다. 저장소의 설치 도우미와 [설치 안내](startup/suite/options/Full.md)는 아직 공개하지 않은 [RC 7 후보](verification/suitePhase3/RESULTS.md#rc-7-후보-도우미-4)다.

| 구성 | 파일 | SHA-256 |
|---|---|---|
| 본체 DLL | `ActiveStartupSuite.dll` | `3F0164C0B5D8483DF49E72FA85A86EA00915664228DBB8C7676A4FE4B759E47A` |
| 본체 INI | `ActiveStartupSuite.ini` | `8CBC8B2402DB5076EA5D59B33D4C2A7888B60F72892D9985FE4D6F07F1C45D16` |
| 공개 Full ZIP | `Boost-Full-1.2.3.6-rc.6.zip` | `84DDA6A0D75B439789106199F9C2D65AF4BBB48B5725F1D04898F646E5FC4E7F` |
| 선택 옵션 MO2 | `ModOrganizer.exe` | `73F34ADE32E5100B83116F0837B90EB080FCB726F8FAFD2AC93757FA1371C1A8` |

공개 RC 6의 본체와 공용 파일은 대형 프로필(플러그인 4,261개)에서도 기능, 저장·재로드, 복구 시험을 통과했다. 시간은 RC 2와 한 짝만 비교했다. [기록](verification/suitePhase3/RESULTS.md#rc-6-full-대형-프로필)

| 단계 | 버전 | 결과 |
|---|---|---|
| Phase 1 | 1.0.0 | 단독 플러그인 10개를 DLL 하나로 합쳤다. [기록](verification/suitePhase1/RESULTS.md) |
| Phase 2 | 1.1.0 | KID 분배와 Compass 대기를 줄였다. [기록](verification/suitePhase2/RESULTS.md) |
| Phase 3 | 1.2.x | OAR, 데이터 로더, 셰이더, 이미지, 글꼴과 모드별 연동을 더했다. [기록](verification/suitePhase3/RESULTS.md) |

## 12월 15일 계획의 결말

| 계획 | 결과 | 설정 |
|---|---|---|
| KID 분배 가속 | 구현했다. KID 3.4.0은 인덱스, 5.0.1은 1.6.1170에서 플러그인 필터를 쓴다. | `KidIndex`, `KidTrial` |
| Compass 6초 대기 생략 | 구현했다. CNO 2.2.0에서 동작한다. | `CompassWait` |
| 폼 조회 표 `FormPages` | 본체에 넣지 않았다. Engine Fixes의 폼 캐시가 같은 지점을 이미 고친다. | 없음 |
| 플러그인 파일 매핑, 형변환 캐시 | FasterSaveAndStartupLoading 2.0.1 기반으로 구현했다. 원본 DLL이 보이면 건너뛴다. | `DataLoader` |
| 비동기 셰이더 | AsyncShaderStartup 1.0.3 기반으로 구현했다. 원본 DLL이 보이면 건너뛴다. | `AsyncGraphics` |
| Faster Cell Lookup | 원본 모드를 그대로 쓰고 진행 창의 완료 대기만 줄인다. | `FclCompletion` |
| OAR 사전 탐색 | 이름 검색과 정렬 갱신은 원본 OAR 3.2.1에서 동작한다. `OarProjects`와 `OarBatch`는 이 버전에서 적용되지 않는다. | `OarNameScan` 외 |
| 공개 라이선스 | GPL-3.0-or-later로 정했다. [LICENSE](LICENSE) | 해당 없음 |

기본 INI에는 모듈 27개가 있다. 1.7.104에서는 `RaceModelProbe`를 제외한 26개다. 모드별 적용 버전은 [RC 4 안내](startup/suite/docs/RC4.md)를 따른다.

## 소스 위치

- `startup/suite/ActiveStartupSuite.cpp`는 SKSE 진입점이다. `SuiteConfig.h`가 설정을 읽고 `SuiteMinHook.h`와 `SuiteModules.h`가 연결과 모듈 등록을 맡는다.
- 모드별 연동은 `startup/kid`, `startup/records`(Modex), `startup/pixels`(Photo Mode, Wheeler), `startup/compass`, `startup/oar`에 있다.
- 설치 도우미는 `startup/suite/options`에 있다. `Setup.cs`가 설치와 복구, `SetupPlan.cs`가 상태 판단과 문구, `SetupWindow.xaml`과 `SetupWindow.cs`가 창, `SetupScene.cs`가 배경 그림, `RunResults.cs`가 실행 결과 판정, `package_full.py`가 Full ZIP을 맡는다.
- 실게임 시험 도구는 `startup/suite/harness`에 있다. 사용 방법은 [하니스 안내](startup/suite/harness/README.md)를 따른다.

## 빌드와 검사

[빌드 안내](BUILD-BOOST.md)의 RC 7, RC 6, RC 4, RC 3, Test 6 절을 차례로 읽는다. VS 2026의 MSVC 14.50과 별도 빌드 루트를 쓴다. 다시 빌드한 DLL은 해시가 달라질 수 있으며 패키지 도구는 실측한 해시만 받는다. 본체를 바꾸면 세 런타임 시험과 대형 프로필 시험을 다시 한 뒤 고정 해시를 갱신한다.

```powershell
python -B -X utf8 -m unittest discover -s tests -p "test_*.py"
python -B tests/check_universal_exports.py --rc4 <DLL>
```

공개 저장소의 CI는 `main` 푸시, PR, 수동 실행에서만 돈다. RC 브랜치 `codex/mod-update-compat`에 푸시해도 자동으로 돌지 않는다.

## 지킬 것

1. 지문이 맞지 않는 모드에는 연결하지 않는다. 검사를 느슨하게 해서 통과시키지 않는다.
2. 게임이나 MO2가 실행 중이면 DLL을 바꾸지 않는다. 실행과 임시 변경 전에 공용 잠금을 잡고, 끝나면 복구를 확인한 뒤 반납한다.
3. 사용자 세이브와 모드 설정을 바꾸지 않는다. 시험은 복제 프로필과 격리한 세이브로 한다.
4. 파일은 휴지통으로 지운다.
5. 측정한 것, 추론한 것, 확인하지 못한 것을 구분해 적는다.

## 남은 확인

- 대형 프로필에서 최신 Modex, KID, Photo Mode의 전용 가속은 시험하지 않았다.
- 1.7.104에서 업데이트된 모드의 전용 가속, PGLite 2.6.0의 실제 동작, Photo Mode 촬영과 갤러리, RDF 종족 교체는 시험하지 않았다.
- 대형 구성에서 반복 로드 후 강제 이동할 때 설치와 미설치 양쪽에서 충돌한 이력이 있다. 원인은 미확정이다.
- KID의 HighHeel 배포 수가 실행마다 499건과 503건으로 갈린다. 미설치에서도 나타난다. 원인은 미확정이다.
- 다른 PC, 다른 모드팩, 장기 저장은 외부 사용자의 시험이 필요하다.
