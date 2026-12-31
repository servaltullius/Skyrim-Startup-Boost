# 통합 본체 인수인계

2026-12-31 KST 기준이다. 이 문서는 12월 15일에 Phase 2 착수 지시서로 시작했다. 당시의 해시, 명령, 제약은 더 이상 맞지 않으므로 새로 썼다. 이전 내용은 `git log -- HANDOFF_PHASE2_ASTRA.md`에서 볼 수 있다. 회차별 근거는 각 단계의 검증 기록에 있다.

## 현재 상태

배포 기준은 1.2.4.0 RC 18 Full이다. 본체와 USVFS 파일은 RC 17의 것이고, MO2가 게임을 띄우는 중에 드물게 꺼지는 결함을 고친 `ModOrganizer.exe`와 도우미 15가 새로 들어간다. [검증](verification/suitePhase3/RESULTS.md#rc-18-full-도우미-15) · [바뀐 것](BUILD-BOOST.md#rc-18-full--1240)

본체 1.2.4.0은 RC 17에서 나왔다. Steam 1.5.97, 1.6.1170, 1.7.104를 지원한다. 여러 모드와 게임이 시작하면서 `Data` 맨 위 폴더를 각자 읽는 대신, 본체가 모드용과 게임용으로 한 번씩 읽은 목록을 쓴다. 세 게임 버전에서 원래 결과와 다른 답이 없었다. 권장하는 구성(CRDW와 Full)의 1.6.1170 대형 프로필에서 메뉴까지의 평균이 RC 16의 60.4초에서 58.3초로 줄었다. 다른 작업 뒤의 첫 실행은 더 오래 걸린다. CRDW를 쓸 수 있는 버전에는 CRDW를 계속 권한다. INI는 `RC14.ini`, 의존성은 RC 15의 것 그대로다. [설치 안내](startup/suite/options/Full.md) · [본체 안내](startup/suite/docs/RC17.md) · [검증](verification/suitePhase3/RESULTS.md#rc-17-full-본체-1240-도우미-14) · [본체의 회차](verification/suitePhase3/RESULTS.md#본체-1240--data-폴더의-목록-나눠-쓰기) · [바뀐 것](BUILD-BOOST.md#rc-17-full--1240)

공개된 최신판은 [1.2.4.0 RC 18 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.4.0-rc.18) 사전 릴리스다(2026-12-31). 앞선 판은 [1.2.4.0 RC 17 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.4.0-rc.17)(2026-12-30), [1.2.3.15 RC 16 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.15-rc.16)(2026-12-29), [1.2.3.14 RC 15 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.14-rc.15)(2026-12-29), [1.2.3.13 RC 14 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.13-rc.14)(2026-12-27), [1.2.3.12 RC 13 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.12-rc.13)(2026-12-26), [1.2.3.11 RC 12 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.11-rc.12)(2026-12-26), [1.2.3.9 RC 11 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.9-rc.11)(2026-12-25), [1.2.3.9 RC 10 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.9-rc.10)(2026-12-25)과 [1.2.3.8 RC 9 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.8-rc.9)이다(2026-12-23). RC 4부터 RC 7까지는 본체 1.2.3.6을 함께 쓴다.

| 구성 | 파일 | SHA-256 |
|---|---|---|
| RC 17·RC 18 본체 DLL | `ActiveStartupSuite.dll` | `B9978C59DCC6E7677F2A0BA713C15C18F13E8A2C9D4B303558BE0D03BE40050E` |
| RC 16 본체 DLL | `ActiveStartupSuite.dll` | `38065A55E31C3F6A39631064EF91985D523489DFD689C3D19775B2B96F15AC26` |
| RC 15 본체 DLL | `ActiveStartupSuite.dll` | `65E51797F149A65B6BD1AF4D6BBF2CE0D21AB6BF0CA5C386E8898FF431F7794E` |
| RC 14 본체 DLL | `ActiveStartupSuite.dll` | `FA79998EC99E9C330966186423C6BA12B28F4FF6DE5011128856C1D59EB0B6E2` |
| RC 13 본체 DLL | `ActiveStartupSuite.dll` | `4C49DF5A1C6D743C8A5611815E638971C586A98E1A5CB707BC218E7026890DDF` |
| RC 12 본체 DLL | `ActiveStartupSuite.dll` | `21458C9D955D3F536C3DDB948D25369EF7874BCC8DA2CE486378405633690A7D` |
| RC 10·RC 11 본체 DLL | `ActiveStartupSuite.dll` | `F1C39A5E4C7112F13EC9128510398F5F8F3633F92F4F45EE22D6FBC55CCB12FC` |
| RC 8·RC 9 본체 DLL | `ActiveStartupSuite.dll` | `C4BFAA9B9AD0EA1EB75269AFAE1E2EC78DE8A2273C492F263090930E5833647A` |
| RC 4~RC 7 본체 DLL | `ActiveStartupSuite.dll` | `3F0164C0B5D8483DF49E72FA85A86EA00915664228DBB8C7676A4FE4B759E47A` |
| RC 14~RC 18 본체 INI | `ActiveStartupSuite.ini` | `312D33091D19DE0288167A0C6A58C08B9F480B4115AC44A595CF663DBF290CE8` |
| RC 13까지의 본체 INI | `ActiveStartupSuite.ini` | `8CBC8B2402DB5076EA5D59B33D4C2A7888B60F72892D9985FE4D6F07F1C45D16` |
| RC 18 Full ZIP | `Boost-Full-1.2.4.0-rc.18.zip` | `C126D3DC06823401C719300C39C8B7DE374CA4927090C24F0541CD50F19860B9` |
| RC 17 Full ZIP | `Boost-Full-1.2.4.0-rc.17.zip` | `BE6E7C566E6ACDEDC8403852B06009CCD540DFAABF4193E5D14DF546457B840A` |
| RC 16 Full ZIP | `Boost-Full-1.2.3.15-rc.16.zip` | `5068D2DC49066220D4FF9B9FC53FA555104C0AB9841407137E10DEA806589DD2` |
| RC 15 Full ZIP | `Boost-Full-1.2.3.14-rc.15.zip` | `26960C7D22FF9727C2ED9A3CD3BBB8E9F4A58E60A07C3AD01F54BB0A6DB141E9` |
| RC 14 Full ZIP | `Boost-Full-1.2.3.13-rc.14.zip` | `BD71E2A311C7413CFC0051C6D8F0187BC9C9783E4CA8E3723351E7671D1688AC` |
| RC 13 Full ZIP | `Boost-Full-1.2.3.12-rc.13.zip` | `FFF6EA3D588B5E652A4B367BE332852CBAE3F5C855F310E26584C049240535BA` |
| RC 12 Full ZIP | `Boost-Full-1.2.3.11-rc.12.zip` | `9BA2B1B975ABA6FAA6039A7E87F1EF832B1C728E18B177B2AD73EDE5EA971E19` |
| RC 11 Full ZIP | `Boost-Full-1.2.3.9-rc.11.zip` | `B06CDC19DC3A51023E6483F26065189F7669ED9CDE227BE4751D65146E8E27D2` |
| RC 10 Full ZIP | `Boost-Full-1.2.3.9-rc.10.zip` | `C08A8CE34EF5B5D42826C5664F5EEA7ED1B3A0CBC61B715E1EED0372BCD7F170` |
| RC 9 Full ZIP | `Boost-Full-1.2.3.8-rc.9.zip` | `1BEB520069D0ECE5E53806C42DC512D31D378D1B015118A01BA8D2472914D14A` |
| RC 8 Full ZIP | `Boost-Full-1.2.3.8-rc.8.zip` | `F42185504E06751A3939C5916EC4DAAAF702CE5A239AC5EF091101221140B557` |
| RC 7 Full ZIP | `Boost-Full-1.2.3.6-rc.7.zip` | `4BE636CAFD0987AC2FA6ECF773CE8A28EB97A45044B44D5FE33FB19F7F4CA26B` |
| RC 18 선택 옵션 MO2 | `ModOrganizer.exe` | `2BEC3556E6DEF644ADE6D5C7AB5DB031EFAD8CB1D72B16D388489A2D912D2C52` |
| RC 17까지의 선택 옵션 MO2 | `ModOrganizer.exe` | `73F34ADE32E5100B83116F0837B90EB080FCB726F8FAFD2AC93757FA1371C1A8` |

공용 파일과 본체 1.2.3.6은 대형 프로필(플러그인 4,261개)에서 기능, 저장·재로드, 복구 시험을 통과했다. 시간은 RC 2와 한 짝만 비교했다. [기록](verification/suitePhase3/RESULTS.md#rc-6-full-대형-프로필) 본체 1.2.3.7은 같은 프로필에서 이미지 전수 대조와 이전판 위 설치, 첫 로드, 되돌리기를 통과했다(T394, T399). 저장·재로드는 격리한 1.5.97과 1.7.104에서만 다시 확인했다. 본체 1.2.3.8도 같은 프로필에서 첫 로드까지 통과했다. 지금 모드로는 T417, 이전 모드 버전 아홉 개로는 T418(전수 대조)과 T419(가속)이다. T414~T416은 다시 빌드하기 전의 본체다. 본체 1.2.3.9도 지금 모드로 첫 로드까지 통과했다(T429). T427과 T428은 종료 보호를 고치는 중의 본체다.

RC 8 Full의 적용 전후는 대형 프로필에서 번갈아 3번씩 쟀다. 메뉴까지 평균 133.0초에서 66.4초이고 첫 로드는 줄지 않았다. [기록](verification/suitePhase3/RESULTS.md#적용-전후의-시간)

| 단계 | 버전 | 결과 |
|---|---|---|
| Phase 1 | 1.0.0 | 단독 플러그인 10개를 DLL 하나로 합쳤다. [기록](verification/suitePhase1/RESULTS.md) |
| Phase 2 | 1.1.0 | KID 분배와 Compass 대기를 줄였다. [기록](verification/suitePhase2/RESULTS.md) |
| Phase 3 | 1.2.x | OAR, 데이터 로더, 셰이더, 이미지, 글꼴과 모드별 연동을 더했다. [기록](verification/suitePhase3/RESULTS.md) |

## 12월 15일 계획의 결말

| 계획 | 결과 | 설정 |
|---|---|---|
| KID 분배 가속 | 구현했다. KID 3.4.0은 인덱스, 4.1.0과 5.0.1은 플러그인 필터를 쓴다. | `KidIndex`, `KidTrial` |
| Compass 6초 대기 생략 | 구현했다. CNO 2.2.0에서 동작한다. | `CompassWait` |
| 폼 조회 표 `FormPages` | 본체에 넣지 않았다. Engine Fixes의 폼 캐시가 같은 지점을 이미 고친다. | 없음 |
| 플러그인 파일 매핑, 형변환 캐시 | RC 14까지는 FasterSaveAndStartupLoading 2.0.1, RC 15부터는 2.1.0 기반이다. 원본 DLL이 보이면 건너뛴다. | `DataLoader` |
| 비동기 셰이더 | AsyncShaderStartup 1.0.3 기반으로 구현했다. 원본 DLL이 보이면 건너뛴다. | `AsyncGraphics` |
| Faster Cell Lookup | 원본 모드를 그대로 쓰고 진행 창의 완료 대기만 줄인다. | `FclCompletion` |
| OAR 사전 탐색 | 이름 검색과 정렬 갱신은 원본 OAR 3.2.1에서 동작한다. `OarProjects`와 `OarBatch`는 이 버전에서 적용되지 않는다. | `OarNameScan` 외 |
| 공개 라이선스 | GPL-3.0-or-later로 정했다. [LICENSE](LICENSE) | 해당 없음 |

기본 INI에는 모듈 31개가 있다. 1.7.104에서는 `CompassWait`를 제외한 30개다. 목록은 `SuiteConfig.h`의 `native104`에 있다. 모드별 적용 버전은 [RC 17 안내](startup/suite/docs/RC17.md)를 따른다.

## 소스 위치

- `startup/suite/ActiveStartupSuite.cpp`는 SKSE 진입점이다. `SuiteConfig.h`가 설정을 읽고 `SuiteMinHook.h`와 `SuiteModules.h`가 연결과 모듈 등록을 맡는다.
- 모드별 연동은 `startup/kid`, `startup/records`(Modex), `startup/pixels`(Photo Mode, Wheeler), `startup/compass`, `startup/oar`에 있다.
- 설치 도우미는 `startup/suite/options`에 있다. `Setup.cs`가 설치와 복구, `SetupPlan.cs`가 상태 판단과 문구, `SetupWindow.xaml`과 `SetupWindow.cs`가 창, `SetupScene.cs`가 배경 그림, `RunResults.cs`가 실행 결과 판정, `package_full.py`가 Full ZIP을 맡는다.
- 실게임 시험 도구는 `startup/suite/harness`에 있다. 사용 방법은 [하니스 안내](startup/suite/harness/README.md)를 따른다.

## 빌드와 검사

[빌드 안내](BUILD-BOOST.md)의 RC 18, RC 17, RC 16, RC 15, RC 14, RC 13, RC 12, RC 11, RC 10, RC 8, RC 7, Test 6 절을 차례로 읽는다. VS 2026의 MSVC 14.50과 별도 빌드 루트를 쓴다. 다시 빌드한 DLL은 해시가 달라질 수 있으며 패키지 도구는 실측한 해시만 받는다. 본체를 바꾸면 세 런타임 시험과 대형 프로필 시험을 다시 한 뒤 고정 해시를 갱신한다.

```powershell
python -B -X utf8 -m unittest discover -s tests -p "test_*.py"
python -B tests/check_universal_exports.py --rc17 <DLL>
```

RC 16의 본체는 `--rc16`, RC 15의 본체는 `--rc15`, RC 14의 본체는 `--rc14`, RC 13의 본체는 `--rc13`, RC 12의 본체는 `--rc12`, RC 10과 RC 11의 본체는 `--rc10`, RC 8과 RC 9의 본체는 `--rc8`로 확인한다.

공개 저장소의 CI는 `main`과 RC 브랜치 `codex/mod-update-compat`의 푸시, PR, 수동 실행에서 돈다. RC 브랜치에서는 본체를 소스로 빌드하고, 공개 파일로 돌 수 있는 Python 시험을 모두 돌린다. 판과 의존성은 `package_full.py`의 고정값에서 읽으므로 새 판을 낼 때 CI를 따로 고치지 않는다. 릴리스를 늦게 공개해서 CI가 배포본을 찾지 못하고 실패하면 손으로 다시 돌린다. 공개하지 않은 파일이 필요한 시험을 더하면 `tests/run_public_ci.py`의 `LOCAL`에 적는다. `main`의 CI는 Test 7의 소스를 검사한다.

1.2.3.15 다음의 판은 1.2.3.16이 아니라 1.2.4.0이다. SKSE의 판 번호는 마지막 자리에 4비트만 쓰므로 1.2.3.16은 1.2.3.0으로 읽힌다. 새 판을 묶을 때 `package_nexus.RCS`에 더하면 `package_nexus`와 `check_universal_exports.py`의 `--rc` 인수가 함께 생긴다.

## 지킬 것

1. 지문이 맞지 않는 모드에는 연결하지 않는다. 검사를 느슨하게 해서 통과시키지 않는다.
2. 게임이나 MO2가 실행 중이면 DLL을 바꾸지 않는다. 실행과 임시 변경 전에 공용 잠금을 잡고, 끝나면 복구를 확인한 뒤 반납한다.
3. 사용자 세이브와 모드 설정을 바꾸지 않는다. 시험은 복제 프로필과 격리한 세이브로 한다.
4. 파일은 휴지통으로 지운다.
5. 측정한 것, 추론한 것, 확인하지 못한 것을 구분해 적는다.

## 남은 확인

- 1.5.97과 1.7.104의 모드별 가속은 작은 구성에서만 [확인했다](verification/suitePhase3/RESULTS.md#rc-12-full-본체-12311-도우미-9). 대형 모드팩과 셰이더 기능을 켠 PGLite는 시험하지 않았다.
- Photo Mode 촬영과 갤러리는 시험하지 않았다. RDF가 이름 있는 NPC 5명의 종족을 바꾼 기록은 본체가 있을 때와 없을 때 같았지만, 화면의 얼굴은 비교하지 않았다.
- 대형 구성에서 반복 로드 후 강제 이동할 때 설치와 미설치 양쪽에서 충돌한 이력이 있다. 원인은 미확정이다.
- KID의 HighHeel 배포 수가 실행마다 499건과 503건으로 갈린다. 미설치에서도 나타난다. 원인은 미확정이다.
- 다른 PC, 다른 모드팩, 장기 저장은 외부 사용자의 시험이 필요하다.
