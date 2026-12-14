# 모드팩 시작 시간 단축 통합 시험판 2

Steam Skyrim SE 1.6.1170에서 쓰는 로컬 시험판이다. MO2 2.5.2, Faster USVFS 0.5.7.2-pr99-alpha.9, SKSE 2.2.8, 해당 런타임용 Address Library로 시험했다. 기존 통합판에 애니메이션 등록과 주문 처리 변경을 추가했다. 이전 통합판의 파일도 포함한다. 공개 배포나 장시간 플레이 검증은 하지 않았다.

## 설치 전 확인

- 원래 사용 중인 Open Animation Replacer 3.0.2, Spell Absorption Rework, SkyPatcher 6.4.1.0, Compass Navigation Overhaul 2.2.0, Infinity UI, KID 3.4.0.1과 이들의 선행 모드 및 설정을 유지한다.
- manifest.json의 stock에 기록한 원래 DLL과 주문 INI의 SHA-256을 확인한다. 특히 SpellAbsorptionRework.ini의 원본이 다르면 이 파일을 그대로 덮을 경우 사용자가 변경한 규칙이 가려질 수 있다. 다른 버전, 별도 수정 구성, 신규 모드팩은 검증 범위 밖이다.
- 이전 개별 개선판이나 첫 통합 시험판 모드를 끈다. 같은 DLL의 다른 복사본을 이름만 바꿔 함께 설치하지 않는다. overwrite의 동명 파일, KID-Startup.audit와 OARStartup.reference 표시 파일도 확인한다. 두 표시 파일은 평소 사용하지 않는다.

## 설치와 복구

1. Manual ZIP을 MO2 밖에서 푼다. 최상위 ZIP에는 소스와 MO2 프로그램용 파일도 들어 있어 모드로 직접 설치할 수 없다.
2. 게임, MO2와 그 인스턴스에서 실행한 프로그램을 종료한다. ModOrganizer.exe 옆의 usvfs_x64.dll을 별도 폴더에 백업하고 원본 해시를 확인한다. manual/usvfs_x64.dll만 그 자리에 복사한다. 이 파일은 **모든 프로필과 실행 도구에 공통**이다. x86 DLL은 그대로 둔다. 첫 통합판의 x64 DLL이 이미 설치되어 있고 해시가 suite.usvfs_hash와 일치하면 교체할 필요가 없다. 기존 원본 백업을 보존한다.
3. 안쪽의 MO2 ZIP을 별도 모드로 설치해 시험 프로필에서 켠다. 원래 모드보다 높은 우선순위로 두고 파일 충돌에서 아래의 실행 파일 네 개와 INI 하나가 이 모드에서 제공되는지 확인한다. 신규 ESP나 모션 생성 작업은 없다.
4. 시작 직후 OpenAnimationReplacer.log에서 DefaultMale과 DefaultFemale의 OARB1 true를 확인한다. SkyPatcher.log에서 해당 주문 INI가 한 번 읽혔는지, SkyrimLoadTrace.log에 DIR1 모드 3과 INI1이 기록됐는지 확인한다. 실제 게임에서는 자주 쓰는 모션과 마법 효과를 확인한다.
5. 복구할 때는 시험 모드를 끈 뒤 게임, MO2, 관련 프로그램을 종료한다. 시험용 x64 DLL을 회수하고 백업 원본을 복원한다. 원본 해시와 원래 각 모드가 최종 제공자인지 확인한다. 안쪽 모드만 끄면 MO2 프로그램 변경은 유지된다.

## 변경 내용

| 상대 경로 | 역할 |
|---|---|
| SKSE/Plugins/OpenAnimationReplacer.dll | 프로젝트를 구성할 때 한시적으로 경로 색인을 만들고 각 프로젝트의 공통 갱신을 묶는다. 기존 중복 필터와 미리 읽기를 유지한다. |
| SKSE/Plugins/SkyPatcher/spell/SpellAbsorptionRework/SpellAbsorptionRework.ini | 두 주문 효과 부여 규칙을 유지하고 동일한 흡수 방지 플래그를 설정하는 네 규칙을 하나로 정리한다. |
| SKSE/Plugins/CompassNavigationOverhaul.dll | 최초 로딩 중 고정 대기를 제거한다. |
| SKSE/Plugins/po3_KeywordItemDistributor.dll | 키워드 판정 후보를 색인한다. |
| SKSE/Plugins/SkyrimLoadTrace.dll | INI 반복 조회를 줄이고 시작 시 USVFS의 폴더 검색 결과 재사용을 제어한다. |

## 소스와 실험 기준

OAR 원저자는 Ersh다. https://github.com/ersh1/OpenAnimationReplacer 의 3.0.2 커밋 db3cf0b552c273fb9140a6ecca296e5e88717dfa를 기반으로 수정했다. 원본과 플러그인 API 호환을 위해 원래 이름과 버전을 유지하므로 별도 시험판 확인에는 매니페스트와 OARB1 로그를 쓴다. 최종 변경 소스는 source/oar, 원본 대비 변경과 재현 코드는 source/startup/batch에 있다. x64 Visual Studio 개발 셸에서 CMake와 Ninja, Windows SDK, vcpkg를 사용한다. 작업 폴더의 startup/batch/build.ps1은 설치 단계 없이 빌드한다. 라이선스는 Docs/OARBatch/licenses와 원본 소스에 포함했다.

비교용 OARStartup.reference는 원래 탐색과 원래 반복 정렬을 켠다. 비교할 때 주문 INI 역시 원본으로 되돌렸다. 별도 대조용 빌드와 SkyrimSpellAudit은 검증에만 사용한다. 이 패키지에 시험 세이브와 사용자 로그는 포함하지 않았다.
