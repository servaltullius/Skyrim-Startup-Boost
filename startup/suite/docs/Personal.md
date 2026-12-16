# 개인 시험용 권장 구성 · 전체 적용

이 압축은 MO2 2.5.2 + USVFS alpha.9 시험 원본 전용입니다. 공개 배포용으로 사용하지 마세요. MO2 실행 파일과 USVFS 네 파일은 해당 설치의 모든 프로필과 외부 도구에 영향을 줍니다. 설치 도구는 기존 모드 파일을 바꾸지 않습니다. 게임에서 저장할 때는 모드 자체가 설정을 다시 쓸 수 있으므로 ESS와 SKSE 세이브 쌍, 모드 설정을 별도 백업하세요. 다른 PC, 장시간 플레이, 모든 외부 도구와의 호환성은 검증되지 않았습니다. 진단 중 다른 플러그인 초기화 구간에서 한 차례 진행이 멈췄습니다. 처음에는 저장하지 않고 확인하세요.

**저장 주의** 1.2.1.9에서 원본 두 번과 비교해 NPC의 HeelsFix·HeightSizeFix 관련 RaceMenu 저장 기록이 달랐습니다. 일부 MCM 설정은 유지됐지만 원인과 장기 영향은 확인 중입니다. 주 세이브를 덮어쓰지 마세요. 별도 프로필과 복사한 세이브로 시험하고, 문제가 생기면 설치를 복구한 다음 시험 전 ESS·SKSE 쌍과 설정 백업을 사용하세요. 설치 도구는 세이브와 모드 설정을 되돌리지 않습니다.

## 설치

1. 이 압축을 MO2 밖의 폴더에 풉니다. 전체 압축을 MO2에 등록하지 마세요. Skyrim SE 1.6.1170, SKSE 2.2.8, Address Library 1.6.1170, Microsoft Visual C++ v14 재배포 가능 패키지 x64 14.50 이상과 x86 14.44 이상, Windows PowerShell 5.1 이상이 필요합니다.
2. MO2, 게임, 편집기와 다른 도구를 전부 종료합니다. 공용 인스턴스는 단독 사용권을 확보합니다. 별도 USVFS 옵션을 먼저 설치했다면 해당 옵션의 Restore로 원본부터 복구합니다.
3. **Start.cmd**를 열고 MO2 선택 → ModOrganizer.exe → 권장 설정 설치 순서로 진행합니다. 상태가 5/5가 되면 본체 ZIP 위치 열기를 누르세요. 0/5는 원본, 중간 값은 복구가 필요한 상태입니다. 다른 MO2 빌드이거나 파일이 다르면 설치가 차단됩니다. 이 경우 본체 ZIP만 사용할 수 있습니다.
4. 명령줄을 선호하면 위 창 대신 압축을 푼 폴더에서 아래 명령을 실행합니다. 예시 경로를 ModOrganizer.exe가 있는 폴더로 바꾸세요.

```powershell
powershell.exe -NoProfile -File ./Manage.ps1 -Root "D:\MO2" -Action Status
powershell.exe -NoProfile -File ./Manage.ps1 -Root "D:\MO2" -Action Install
```

5. 5/5 확인 후 MO2에서 기존 ActiveStartupSuite를 끄고 **Install-in-MO2.zip**만 새 모드로 설치해 켭니다. 기존 FasterSaveAndStartupLoading, PluginFileMap, EnableParentIndex, AsyncShaderStartup이 별도 설치돼 있으면 같은 기능이 중복되지 않도록 확인합니다. 본체는 해당 DLL이 보이면 관련 모듈을 건너뜁니다. OAR, PGLite, Modex는 원본을 유지합니다.
6. MO2에서 평소대로 SKSE를 실행합니다. 설치 전후 세이브, 모드 수와 플러그인 수를 대조합니다. 파일 누락, 오류나 이상 동작이 있으면 저장하지 말고 종료합니다.

## 복구

MO2에서 본체를 끄고 모든 프로그램을 종료한 뒤 Start.cmd에서 동일한 MO2를 선택하고 **원본 복구**를 누릅니다. 명령줄로도 가능합니다.

```powershell
powershell.exe -NoProfile -File ./Manage.ps1 -Root "D:\MO2" -Action Restore
powershell.exe -NoProfile -File ./Manage.ps1 -Root "D:\MO2" -Action Status
```

원본은 MO2 루트의 Startup-backup-252-alpha9에 남습니다. 0/5이면 원본입니다. 일부 파일만 바뀌었으면 게임을 시작하지 말고 Restore를 다시 실행하세요. 모르는 해시나 손상된 백업은 자동으로 덮어쓰지 않습니다. MO2를 업데이트하기 전에 복구하세요. 원본 USVFS의 깊은 하위 폴더 연결 실패가 상위에 전달되지 않을 수 있는 제약이 남습니다.
