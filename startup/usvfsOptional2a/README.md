# USVFS Optional 0.5.7.2-pr99-alpha.9-opt.2a

독립 시험 빌드입니다. MO2 루트의 가상 파일 시스템을 교체하며 해당 인스턴스의 **모든 프로필과 도구**에 영향을 줍니다. 게임 Data 폴더용 플러그인이나 SKSE 본체 패키지는 포함하지 않습니다. 60초 기동과 다른 MO2 버전의 호환성은 보장하지 않습니다. 현재 공개 배포를 권장하지 않습니다.

## 설치와 복구

Windows x64에서 **Microsoft Visual C++ v14 재배포 가능 패키지 14.44 이상**을 x64와 x86 모두 설치합니다. 도구 폴더에 별도로 들어 있는 구버전 런타임은 시스템 설치 후에도 우선될 수 있습니다.

1. MO2와 그 인스턴스의 게임, 편집기, 프록시를 모두 종료합니다. 공용 인스턴스에서는 먼저 단독 사용권을 확보합니다.
2. ModOrganizer.exe 옆의 다음 네 파일을 한 세트로 별도 폴더에 복사해 SHA-256을 기록합니다. 아래 시험 원본과 버전 또는 해시가 다르면 이 시험 결과를 적용할 수 없습니다. 복구 원본을 따로 보관합니다.

| 파일 | 시험 원본 alpha.9 SHA-256 |
| --- | --- |
| usvfs_x64.dll | 46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1 |
| usvfs_x86.dll | 39A60B09340E10A68E9AE57F68C0715AAF356B72B2F13D0618D9F311CE633060 |
| usvfs_proxy_x64.exe | 996622D4DEA22E8CD9EA0437B63942BB70D2567FACCC9ED47462ABDD2D929E94 |
| usvfs_proxy_x86.exe | 7393C8F90C9F492A4E249CB5A5BFBD8EA5AC83AB24435C8C0EB3CC8D2C0EDBA3 |

3. SHA256SUMS와 압축 해제한 파일을 대조하고 manual 폴더 안의 네 파일만 ModOrganizer.exe 옆으로 복사합니다. 구버전과 혼용하지 않습니다. MO2 모드 설치 기능은 사용하지 않습니다.
4. 저장 없이 시험합니다. MO2 logs의 새 usvfs 로그에서 MO2와 실행 도구 양쪽의 버전 및 초기화 성공을 확인합니다. 오류나 파일 누락이 있으면 저장하지 말고 종료합니다.
5. 복구할 때는 다시 모든 프로세스를 종료하고 백업한 네 파일을 함께 돌려놓습니다. Get-FileHash로 네 해시가 모두 설치 전 기록과 같은지 확인합니다.

## 변경과 제한

2026-12-16 SkyrimStartup contributors. GPL-3.0-or-later.
[Illustar0/usvfs v0.5.7.2-pr99-alpha.9](https://github.com/Illustar0/usvfs/tree/5f803d57295c6e485ca094e225b4bc03ab18d48a)에서 버전 표기, 삽입 커서, 절대 드라이브 경로 조회, 공유 메모리 확장 기준을 수정했습니다. 원본의 동기 디렉터리 열거와 훅 라이브러리를 유지했습니다.

순방향 트리는 4 MiB로 시작합니다. x64 작성자는 현재 블록이 4 MiB 이상 64 MiB 미만일 때만 공간이 소진되면 4배 확장을 시도하고, 할당 실패 시 2배를 시도합니다. 64 MiB부터는 2배입니다. 보통 4 → 16 → 64 → 128 → 256 MiB로 늘어납니다. x86 작성자는 항상 2배로 확장합니다. 두 아키텍처 모두 다른 프로세스가 만든 블록에 연결하면 그 블록 전체를 매핑합니다. 70 MiB 정도의 트리는 128 MiB 블록에 들어가며 128 MiB를 넘으면 x86 자식도 256 MiB 이상의 연속 가상 주소 공간이 필요할 수 있습니다.

## 대응 소스와 빌드

source/src에는 수정된 전체 소스가 있습니다. source/optional.patch는 원본 커밋 대비 변경 내역이며 동봉 소스에 다시 적용하지 않습니다. Windows에서 PowerShell 7, MSVC x64 및 x86 도구와 Windows SDK, Ninja, CMake, Git, 부트스트랩된 vcpkg가 필요합니다. 시험 환경은 Visual Studio 2022 Community와 v143 14.44.35207, vcpkg 6d7bf7ef2193e2d1c5798a5ff8811d533104c861입니다. source/triplets는 두 아키텍처에서 MSVC v143 14.44와 동적 CRT를 지정합니다. 의존성은 source/src/vcpkg-configuration.json에 지정한 레지스트리에서 받습니다. 짧은 새 경로를 지정하십시오.

```powershell
pwsh -NoProfile -File .\source\build.ps1 -Root G:\usvfs-build -Vcpkg "$HOME\vcpkg"
```

네 파일은 지정한 경로의 candidate 폴더에 생성됩니다. 도구 체인과 시간 정보에 따라 빌드 바이트가 달라질 수 있습니다. 라이선스 전문과 원본 추가 조항은 LICENSE, 원본 외부 라이브러리 고지와 실제 빌드 의존성의 저작권 표기는 licenses 폴더에 있습니다. 무보증 소프트웨어입니다.

usvfs - User-Space Virtual File System, Copyright (C) Sebastian Herbord
Copyright (C) 2015-2024 Sebastian Herbord, ModOrganizer2 Team
[USVFS 저장소](https://github.com/ModOrganizer2/usvfs)
