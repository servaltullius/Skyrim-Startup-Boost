# Beta 1 공통판 실측 결과

`SkyrimStartup-AE1170-Beta1-Common-1EF9A84B10.zip`  
SHA-256 `1EF9A84B1099117F66D681B57CDC05D803A5894319F7E6D2CE9974F720DD5370`  
매니페스트 SHA-256 `15396B15ACD89C944252F56F3913DDCD4936A74179EB19A2E3B95204F9306B03`

## 구성과 실측 범위

| 선택 | 누적 파일 | 조건과 검증 범위 |
|---|---:|---|
| `clients` (기본) | 37 | KID·OAR·SkyPatcher 원본 3개 필요. 같은 MO2의 판정 가능한 정상 프로필 6/6에서 선행 파일 일치 |
| `--mode beta1` | 42 | 전체 실측 구성. 의존성 10개와 게임 루트의 `d3dx9_42.dll` 필요. 정상 프로필 1/6 일치 |
| `--mode core` | 29 | 개별 모드 의존성 0개. 공통 SKSE와 Address Library 필요 |
| `--mode vfs` | 4 | MO2의 USVFS만 교체. 잔여 시험 파일도 검사 |

Beta 1은 Waves 1–3과 StartupVMSync.dll V2를 묶은 로컬 연구용 키트다. 파일 조건 일치는 플레이 호환성을 보장하지 않는다.
현 빌드의 `clients`, `core`, `vfs` 단독 구성은 인게임 실구동 미확인이다. 검증 범위는 격리 리허설과 실환경 읽기 전용 검사까지이며 결과는 각각의 실행 기록에서 확인한다.

- 전체 42파일과 **RootFolders-135 동반 적용** 상태에서 `vmsyncTrial/V1..V8` 8/8 PASS. MO2 시작부터 메뉴 입력 준비까지 중앙값 **50.833초**, 평균 51.0835초, 범위 49.957~52.885초였다. Windows 파일 캐시가 유지된 한 PC의 결과다.
- V1~V8 전 회차에서 사전 생성된 D3D 캐시(84건, 118/118 적중)와 폰트 캐시(22종, 22/22 적중)를 재사용했다. **42파일 Beta 1 구성의 빈 캐시 최초 실행 시간은 미확인이다.**
- 성능 비교 기준선은 `bgvmAbTrial`의 S1~S3 평균 56.249초와 A1~A3 평균 53.117초다. 이때 A1은 53.996초다.
- **세이브 무결성 PASS**는 순정 `integrityTrial/A1`(175.774초)와 `vmsyncTrial/V1`(50.740초) 한 쌍에서 확인했다. 저장·재로드와 지역 이동, ESS 지정 항목, SKSE 플러그인 43개 보존을 확인했다. SKSE 바이트 일치는 40개다. 저장 전과 재로드 후 MCM 스크립트 109개는 원문 비교가 달랐고 `fadeTattoos_mcm`와 `fadetattoos_mcm`의 대소문자를 정규화하면 일치했다.
- 저장 전과 재로드 후 모두 활성 효과는 A1 377개, V1 378개였다. V1에만 지속시간 30초인 `Armor XP Cooldown` 효과가 하나 더 있었다. 이 차이만으로 세이브 손상 여부를 판단할 수 없다.

## 사용 조건과 복원

- FastFind는 실행 중 `mods\`가 읽기 전용이라는 전제에서 사용한다. TAKEALOOK에서만 mode 1 감사 258,569건, `different=0, openDifferent=0`을 확인했다. 다른 환경에서는 먼저 감사하거나 `check`와 `enable` 양쪽에 `--no-fastfind`를 붙여 가속 스위치를 제외한다. 이때 core 28개, clients 36개, beta1 41개이며 vfs는 이 옵션을 받지 않는다.
- StartupVMSync와 ActiveToolhelpFast는 설치에 성공해도 실행 중 대상 검증에 실패하면 동기 처리로 폴백하거나 가속을 비활성화할 수 있다.
- 전체 구성은 Engine Fixes 원본과 프리로드 표시 파일, Compass Navigation Overhaul(CNO), LoadAccel과 Faster Cell Lookup의 원본 DLL·INI를 검사한다. CNO에는 Infinity UI와 기존 UI 리소스가 필요하다. EngineFixes FormPages에는 `[Patches] bFormCaching=true`가 필요하다. EngineFixesCustom.toml이 우선하며 설정이 꺼졌거나 해석할 수 없으면 경고한다.
- 동반 도구 `SkyrimStartup-RootFolders-135-34A54D2CC7.zip`는 별도 ZIP이다. 실측 구성을 재현하려면 별도 폴더에 풀고 그 폴더의 `검사.cmd` → `적용.cmd` → `확인.cmd`로 설치한다. 종료 후 본체와 동반 도구 폴더에서 각각 `복원.cmd`를 실행한다.
- 복원해도 로그와 사용자 캐시 `%LOCALAPPDATA%\SkyrimStartup\D3DCache\startup-v1.bin` 및 `%LOCALAPPDATA%\SkyrimStartup\FontCache\fonts-v1.bin`는 보존된다.
- 재부팅 후 콜드 OS 캐시, 실물 키보드 입력, 장시간 플레이, 다른 PC·모드팩과 외부 재배포 법률 검토는 미확인이다.

## StartupVMSync 실행 기록

| 회차 | 메뉴 준비(초) | 완료 작업 | 대기 횟수 |
|---|---:|---:|---:|
| V1 | 50.740 | 59,187 | 2 |
| V2 | 52.885 | 59,187 | 5 |
| V3 | 52.000 | 59,187 | 2 |
| V4 | 51.472 | 59,187 | 4 |
| V5 | 50.926 | 59,187 | 2 |
| V6 | 50.624 | 59,187 | 2 |
| V7 | 49.957 | 59,187 | 2 |
| V8 | 50.064 | 59,187 | 3 |
