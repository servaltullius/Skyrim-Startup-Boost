# Skyrim 모드팩 시작 시간 단축 통합 시험판

로컬 시험용이다. Steam Skyrim SE 1.6.1170, 해당 버전의 SKSE와 Address Library, MO2 2.5.2, Faster USVFS 0.5.7.2-pr99-alpha.9 환경에서 확인했다. CNO 2.2.0, Infinity UI, KID 3.4.0.1과 기존 모드의 선행 모드, 설정 파일을 그대로 유지한다. 다른 런타임과 모드 조합, 장시간 플레이는 검증하지 않았다.

## 적용 범위

- Compass Navigation Overhaul의 시작 시 고정 대기 6초를 제거했다. Infinity UI 등록과 HUD 초기화는 유지한다.
- Keyword Item Distributor는 규칙을 미리 분류해 기존 판정 함수에 넘길 후보를 줄인다. 기존 규칙 순서가 실행마다 달라질 수 있어 HighHeel 집계도 달라질 수 있다.
- SkyrimLoadTrace 하나가 INI 처리와 USVFS 목록 재사용을 함께 맡는다. 시작 시 파일에 없는 단순 숫자 설정을 반복 조회할 때 앞선 두 회차의 관측이 일치해야 결과를 재사용한다. 판정이 불확실한 경우 기존 읽기를 실행한다. 설정 파일을 편집하지 않는다.
- x64 USVFS는 앞선 가상 폴더 트리와 경로 조회 최적화를 포함한다. 게임 시작 중 지정된 5개 리소스 트리에서 같은 폴더를 검색할 때 이미 읽은 항목을 재사용한다. 검색 결과를 다음 실행으로 넘기지 않는다.

## 시험 설치

1. 바깥쪽 Manual ZIP을 MO2 밖의 임시 폴더에 푼다. 안쪽의 MO2 ZIP과 manual 폴더의 DLL은 적용 위치가 다르다. 원본과 시험판 해시는 manifest.json에서 확인할 수 있다.
2. 원본 CNO와 KID 모드는 그대로 둔다. 같은 DLL을 대체하는 개별 시험판, 이전 SkyrimLoadTrace, 다른 계측판은 끈다. 파일명을 바꿔 중복 로드하지 않는다. KID-Startup.audit를 켜지 않는다.
3. 게임과 MO2, 해당 인스턴스의 다른 실행 도구가 모두 종료된 상태에서 ModOrganizer.exe 옆의 usvfs_x64.dll을 별도 폴더에 백업한다. 원본과 백업의 SHA-256이 manifest.json의 stock.usvfs_hash와 일치하는지 확인한다. 일치할 때만 manual/usvfs_x64.dll을 그 자리에 적용한다. x86 파일은 유지한다. 이 변경은 **해당 MO2의 모든 프로필과 도구에 공통**이다.
4. 안쪽 MO2 ZIP만 별도 모드로 설치한다. 시험 프로필에서 활성화하고 원본 CNO와 KID보다 높은 우선순위로 둔다. 파일 충돌 화면에서 SKSE/Plugins 아래 세 DLL의 최종 제공자를 확인한다. overwrite에 동명 파일이 있으면 먼저 기존 구성을 점검한다.
5. 게임을 실행하고 같은 회차의 로그를 확인한다. usvfs 버전 끝이 tkl.2-scan3이어야 한다. SkyrimLoadTrace.log에 DIR1 모드 3부터 ENDDIR까지, INI1부터 ENDINI까지 각각 한 번씩 기록된다. KID 로그에는 Startup index와 audit=false가 표시된다. MO2 ZIP만 사용하면 USVFS 개선은 적용되지 않는다. 이 조합만의 단축 폭은 따로 측정하지 않았다.

## 복구

시험 모드를 비활성화하고 게임, MO2, 관련 도구를 모두 종료한다. 시험용 usvfs_x64.dll을 별도 폴더로 옮기고 원본 백업을 복원한 뒤 해시를 다시 대조한다. MO2를 다시 열면 CNO와 KID가 원래 모드에서 제공되고 시험용 SkyrimLoadTrace가 없어야 한다. SKSE 모드만 꺼도 MO2 공통 DLL은 그대로 남으므로 두 위치를 모두 확인한다.

## 개발 기록

통합 SKSE 클라이언트는 x64 MSVC 개발 셸에서 startup/trace/build-msvc.ps1의 -StartupSuite로 빌드한다. CommonLibSSE-NG 빌드와 DirectXMath, DirectXTK, spdlog 경로를 지정한다. 빌드 산출물 SkyrimLoadTraceSuite.dll의 설치 이름은 SkyrimLoadTrace.dll이다. 기존 개별 빌드 옵션은 별도로 유지했다. source 폴더에 변경 소스와 빌드 입력을, licenses와 내부 ZIP의 Docs에 저작권 및 라이선스 안내를 포함했다. 비교 스크립트는 개발 폴더의 로컬 실행 로그와 이전 대조군 자료를 읽는다. 게임, 세이브, 로컬 로그는 패키지에 포함하지 않는다.
