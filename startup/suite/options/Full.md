# Skyrim Startup Boost · Full 1.2.3.6 RC 6 · 도우미 3

**RC 4 또는 RC 5를 이미 설치했다면** RC 6 Full ZIP을 새 폴더에 풀고 도우미만 실행하세요. 기존 모드 폴더와 백업은 유지하세요. 본체가 같아서 MO2의 모드 이름과 본체 표시에 RC 4가 남는 것이 정상입니다. 기존 프로필에서 설치나 복구를 다시 누를 필요가 없습니다.

**처음이라면 Full ZIP을 게임과 MO2 밖에 풀고 `설치 시작 - Start Setup.exe`를 실행하세요.** 이전 BoostManager와 Manual 폴더는 열 필요가 없습니다. 실행 파일은 서명되지 않았습니다. Windows에서 경고가 뜨면 배포처와 ZIP의 SHA-256을 먼저 대조하세요. 확인이 어렵다면 실행하지 마세요. 전체 압축을 MO2에 넣으면 설치되지 않습니다.

1. MO2에서 시험할 프로필을 복제하고 프로필별 저장을 켭니다. 프로필과 같은 이름의 .ess·.skse 저장 쌍, %LOCALAPPDATA%\SkyrimStartup의 FontCache와 D3DCache가 있다면 따로 복사하세요. 게임과 MO2, 관련 도구를 닫습니다.
2. 사용 중인 ModOrganizer.exe 또는 폴더를 창에 놓거나 **찾아보기**로 선택합니다. 인스턴스와 프로필을 확인하세요. 여러 인스턴스가 있으면 직접 선택합니다. 전역 인스턴스는 해당 MO2에서 사용하는 것인지 확인하세요.
3. **권장 구성 설치** 또는 **전체 설치**를 누르고 변경 목록을 확인하세요. 본체는 선택한 프로필에서만 켭니다. MO2 Refresh 및 USVFS 옵션은 같은 MO2를 쓰는 **다른 게임을 포함한 모든 인스턴스·프로필과 외부 도구**에 영향을 줍니다. 원하지 않으면 체크를 풀어 본체만 설치하세요.
   - 1.7.104는 **본체와 USVFS**를 권장합니다. 시험에서 MO2 Refresh가 메뉴 전환을 지연시켜 기본값은 MO2 원본 유지입니다. Refresh도 쓰려면 별도로 체크하세요. 이미 다섯 파일을 적용했다면 본체를 켠 채 **공용 파일 복구**를 누르고 **USVFS 적용**만 체크한 뒤 **공용 옵션 적용**을 누르세요. MO2를 여러 인스턴스에서 공유하면 이 선택은 다른 게임 버전에도 적용됩니다. 이전판 프로필과 공용 파일은 동의 없이 변경하지 않습니다.
4. 결과를 보고 MO2에서 **설치한 프로필**을 골라 SKSE로 실행하세요. 도우미는 MO2의 시작 프로필을 바꾸지 않습니다. 메뉴까지 진입한 뒤 게임과 MO2를 닫고 **다시 확인**을 누르세요. 누락 경고가 없는 세이브 사본으로 시험하세요.

## 확인할 항목

- **설치 확인 완료 4/4**는 본체 파일, 프로필 활성화, MO2 1개와 USVFS 4개 및 공용 원본 백업이 확인된 상태입니다. 게임 실행과 단축 시간은 별도입니다.
- **본체만 설치**가 뜨면 공용 파일 두 줄과 **상세 기록 및 복사** 또는 **결과와 원인 보기**를 확인하세요. 기존 옵션이 MO2 1/1과 USVFS 4/4로 표시되면 유지됩니다. 공용 파일 버전이나 Qt가 다르면 교체를 건너뜁니다. MO2를 다운그레이드하지 마세요. 원본 유지 기록 없이 일부만 적용된 경우 기존 공용 파일을 먼저 복구하고 다시 확인하세요.
- **프로필**에 기존 버전이 보이면 이 프로필에서 이전판 체크만 해제합니다. 확인된 이전 DLL·INI 조합만 전환합니다. 수정 설정, 여러 제공자, 다른 파일이 섞인 이전판은 MO2의 Data 탭에서 ActiveStartupSuite.dll과 .ini를 확인하세요. 기존 파일을 임의로 덮지 마세요. 수동 설치된 같은 본체는 MO2에서 관리하세요.
- **최근 실행**은 문서의 My Games\Skyrim Special Edition\SKSE\ActiveStartupSuite.log에서 확인합니다. 모든 프로필이 공유하므로 시각을 대조하세요. 본체 초기화와 메뉴 도달, SUITE_COMPAT에 기록된 사용·비교·기본 처리 등을 구분합니다. 기록이 없으면 판단할 수 없습니다. 공통은 파일 읽기·문자열·형변환 중 실제 처리와 비교가 기록된 개수입니다. 모드 전용은 전용 처리와 KID 인덱스, 문자 변환은 별도로 검증된 단순 변환입니다. 모드 전용이 0이어도 다른 기능은 동작할 수 있습니다. 상세 창에서 적용되지 않은 항목과 사유를 보거나 경로와 프로필을 뺀 요약을 복사할 수 있습니다. [Core guide](Docs/RC4.md)
- **손상·불일치·오류**가 나오면 게임 실행과 저장을 멈추고 해당 원본, 백업, 로그를 보존하세요. 백업이 손상되거나 없으면 폴더를 보존하고 모드팩 배포자에게 같은 버전의 원본 파일 복구를 요청하세요. 본체나 옵션을 임의로 삭제하거나 다른 관리자와 섞어 쓰지 마세요. 강제 이동을 동반한 반복 로드에서 설치·미설치 모두 충돌한 이력이 있습니다. 원인과 장기 안정성은 확인 중입니다.

모드 업데이트 후에는 상세 결과에서 Modex / cell_stream, KID / plugin_filter 또는 KID 키워드 인덱스, PhotoMode / wic 또는 wic_icons를 확인하세요. TEXT는 문자 변환만 따로 집계합니다.

## 모드별 가속 결과 읽기

첫 줄에서 작동한 기능 수나 확인할 항목을 먼저 읽으세요. **공통 3/3 · 모드 전용 0**이면 공통 세 기능은 작동했고 전용 가속의 실제 사용은 확인되지 않았습니다. 가속 상태 앞에 **추가**가 붙으면 추가 연동입니다. 문자 변환도 별도로 표시합니다. 모드가 없거나 기록이 부족한 항목도 펼쳐 볼 수 있습니다. **미적용** 중 버전 제한이나 기존 기능과의 중복은 해당 기능을 건너뛴 이유를 확인하세요. **로그 오류**가 있다면 저장을 멈추고 상세 기록을 보관하세요.

RC 4 본체와 공용 파일은 그대로입니다. 이미 설치한 경우 새 도우미만 열어 같은 MO2와 프로필을 확인하세요. 재설치할 필요가 없습니다. 결과 화면은 **모든 프로필이 공유하는 최근 실행**을 보여 줍니다. 메인 메뉴에 도달한 시각과 대상이 맞는지 확인하세요. 프로필을 바꾼 경우 **모드별 가속 보기**로 열 수 있습니다. **설치 상태 및 복구**로 돌아가면 대상과 기존 설정을 확인할 수 있습니다.

| 가속 상태 | 해석 |
|---|---|
| 가속 사용 | 표시한 작업을 실제로 처리했습니다. 횟수는 단축 시간이 아닙니다. |
| 대상 없음 | 이번 실행에 해당 작업이 없었습니다. 설정을 바꿀 필요가 없습니다. |
| 미적용 | 모드의 원래 처리를 사용했습니다. 행을 선택해 사유와 조치를 확인하세요. |
| 일부 적용 | 지원하는 작업만 가속했습니다. 나머지는 모드의 원래 처리를 사용했습니다. |
| 비교만 | 결과만 대조했습니다. 가속 사용 횟수에서 제외합니다. |
| 모드 미감지 / 확인 불가 | 미감지는 실행 중 해당 모드를 찾지 못한 경우입니다. 기록이 없거나 부재와 미지원을 구별할 수 없으면 확인 불가입니다. 체크박스를 켜면 이 항목도 보입니다. |
| 확인 필요 / 오류 | 불완전한 기록은 시각과 로그를 다시 확인하세요. 오류 또는 비교 차이가 있으면 저장을 멈추고 기록을 보관하세요. |

**문자 변환은 별도 기능입니다.** 예를 들어 KID의 전용 가속이 ‘가속 사용’이고 문자 변환이 ‘대상 없음’이면 필터는 작동했으며 변환 대상이 없었다는 뜻입니다. ‘—’는 별도 문자 변환 기록이 없다는 뜻입니다. 수치는 기능별로 집계하므로 OAR의 이름 검색과 정렬은 각각 표시합니다. 추가 연동은 기존 모드 전용 횟수와 구분합니다. 상세 기록에서 실제 사용·비교 횟수와 원래 사유를 볼 수 있습니다.

## 지원과 복구

Windows x64, .NET Framework 4.8, VC++ x64 14.50 이상이 필요합니다. Steam 1.5.97 / 1.6.1170 / 1.7.104 각각에 SKSE64 2.0.20 / 2.2.8 / 2.3.1과 스크립트, 해당 Address Library(1.7.104는 V5)를 준비하세요. 검증한 파일만 지원하며 1.6.640·GOG·VR은 제외합니다. 로컬 고정 디스크에서 일반 폴더를 사용하세요. 연결 경로·일부 긴 경로·특수 배포 구성은 자동 설치가 제한됩니다. 공용 옵션은 MO2 2.5.2 공식판과 번들 USVFS 또는 0.5.7.2-pr99-alpha.9, VC++ x86 14.44 이상이 대상입니다.

게임과 도구를 닫고 같은 EXE를 다시 실행합니다. 백업이 누락되거나 손상됐으면 덮어쓰지 말고 배포자에게 같은 버전의 원본을 요청하세요. 마지막으로 작업에 성공한 대상은 %LOCALAPPDATA%\SkyrimStartup\Setup-RC2.txt에 기록됩니다. **본체 되돌리기**는 선택한 프로필의 SkyrimStartupBoost-1236.restore 기록으로 Boost 체크 상태를 복원합니다. 다른 프로필도 쓰거나 원래 존재한 폴더, 외부로 지정한 모드 폴더는 보존할 수 있습니다. 복사·이동한 프로필은 복구 기록을 확인하고 그 프로필만 되돌립니다. 수정한 설치 폴더는 보존합니다. 이전판이 사라지거나 달라지면 다시 켜지 않고 결과를 알립니다. 이전판으로 돌아갈 계획이면 이전 모드와 백업을 보관하세요. **공용 파일 복구**는 MO2 옆 SkyrimStartupBoost.backup-v1의 원본을 사용합니다. 둘 다 설치했다면 두 복구를 각각 실행하고 결과를 확인하세요. 도우미는 세이브와 캐시를 다루지 않습니다. 필요하면 직접 보관한 사본으로 복원하세요.

RC 2 또는 RC 3 도우미가 설치한 본체는 이전 모드 폴더와 복구 기록을 보관하세요. RC 6 도우미로 본체를 되돌리면 변경되지 않은 이전판을 다시 켭니다. 공용 파일은 별도 복구 대상입니다.

직접 설치할 경우에만 Manual 아래의 -MO2.zip 하나를 사용하세요. [Core guide](Docs/RC4.md) · 공용 파일 라이선스는 Docs/NOTICE.md, 도우미 코드는 Docs/Manager에 있습니다.

## English

Full RC 6 includes Setup 3 and the unchanged RC 4 core. The RC 4 name in MO2 is intentional. Keep your existing mod folder and restore records. Open the updated helper on the same profile without reinstalling. Check the timestamp of the shared log. The result view separates dedicated work from optional text conversion. **Active** means a recorded use, **No work** means no eligible input, and **Not applied** means original processing. **Partial** means only some work was accelerated. A comparison alone does not count as use. Show absent and unknown entries to distinguish missing modules from insufficient evidence. Select a row for guidance. **Setup and recovery** returns to the original controls.

Extract Full outside MO2 and Skyrim. Back up the profile, matching .ess and .skse files and shared FontCache / D3DCache. Clone the profile with local saves. Close MO2, the game and other tools. Run **설치 시작 - Start Setup.exe**, choose English if needed, drag in ModOrganizer.exe, select the instance and profile and review the changes. **Install all** with Refresh enabled activates the core in this profile and changes MO2 and USVFS for **all instances, games, profiles and external tools** using that installation. Uncheck the shared option for core only. Do not install the outer ZIP into MO2 or install Manual a second time.

The installer is unsigned. Verify the source and ZIP checksum before use. The core-only guide refers to manual installation. On 1.7.104 the recommended option installs the core and USVFS while keeping stock MO2. Enabling Refresh can delay menu opening. To switch from a previous full install, keep the core enabled, restore shared files, then select just USVFS and apply shared options. This affects all instances using the same MO2. The log separates common, dedicated and text acceleration. Preserve original mods and backups. If backups are damaged or missing, ask your pack maintainer for matching originals before launching.

Requires Windows x64, .NET Framework 4.8, VC++ x64 14.50+, Steam 1.5.97 / 1.6.1170 / 1.7.104 with SKSE 2.0.20 / 2.2.8 / 2.3.1 respectively, matching scripts and Address Library (V5 for 1.7.104). Shared options require verified MO2 2.5.2, bundled USVFS or 0.5.7.2-pr99-alpha.9 and VC++ x86 14.44+. Do not downgrade. Unrecognized inputs, links or conflicting providers may prevent setup.

The installation checks cover files and profile activation. Choose this profile in MO2, launch SKSE to the menu, close both and refresh. The timestamped SKSE log is shared across profiles. View details for reported integrations. Missing records are inconclusive. Test only copies of saves with no missing masters. Earlier repeated reloads and forced travel crashed both with and without Boost. Stop saving on errors, preserve logs and backups. Reopen setup on the same target. Use **Undo core** for this profile and **Restore shared files** separately for all users of this MO2. Saves and caches need your own backups. [Core guide](Docs/RC4.md)
