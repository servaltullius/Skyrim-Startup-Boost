# USVFS Optional 0.5.7.2-pr99-alpha.9-opt.2b

독립 시험 빌드입니다. MO2 루트의 가상 파일 시스템을 교체하며 해당 인스턴스의 **모든 프로필과 도구**에 영향을 줍니다. 게임 Data 폴더용 플러그인이나 SKSE 본체 패키지는 포함하지 않습니다. 60초 기동과 다른 MO2 버전의 호환성은 보장하지 않습니다. 현재 공개 배포를 권장하지 않습니다.

## 설치와 복구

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
[Illustar0/usvfs v0.5.7.2-pr99-alpha.9](https://github.com/Illustar0/usvfs/tree/5f803d57295c6e485ca094e225b4bc03ab18d48a)에서 버전 표기, 삽입 커서, 절대 드라이브 경로 조회, 공유 메모리 확장, 재귀 연결의 하위 폴더 열거를 수정했습니다. 공식 MO2 릴리스와 별개입니다.

순방향 트리는 4 MiB로 시작합니다. x64는 기존 용량이 4~64 MiB이고 공간이 소진되면 4배 확장을 먼저 시도하고 실패하면 원래의 2배 확장으로 돌아갑니다. x86은 기존 2배 확장을 유지합니다. 큰 팩에서 실제로 256 MiB 이상 필요할 수 있습니다. 일반 재귀 연결에서 형제 디렉터리가 8개 이상일 때 최대 3개의 목록 읽기를 미리 보내고, 원래 깊이 우선 순서에 맞춰 단일 작성자가 반영합니다. 호출 사이에 작업을 보류하지 않습니다. 연결 도중 원본이 바뀌면 열거 시점에 따라 관찰 결과가 달라질 수 있습니다. 별도 경로 캐시를 저장하지 않습니다. 원본 훅 라이브러리는 수정하지 않았습니다.

## 대응 소스와 빌드

source/src에는 수정된 전체 소스가 있습니다. source/optional.patch는 원본 커밋 대비 변경 내역이며 동봉 소스에 다시 적용하지 않습니다. Windows에서 PowerShell 7, MSVC x64 및 x86 도구와 Windows SDK, Ninja, CMake, Git, 부트스트랩된 vcpkg가 필요합니다. 시험 환경은 VS 18 Community와 MSVC 19.50입니다. 의존성은 source/src/vcpkg-configuration.json에 지정한 레지스트리에서 받습니다. 짧은 새 경로를 지정하십시오.

```powershell
pwsh -NoProfile -File .\source\build.ps1 -Root G:\usvfs-build -Vcpkg "$HOME\vcpkg"
```

네 파일은 지정한 경로의 candidate 폴더에 생성됩니다. 도구 체인과 시간 정보에 따라 빌드 바이트가 달라질 수 있습니다. 라이선스 전문과 원본 추가 조항은 LICENSE, 원본 외부 라이브러리 고지와 실제 빌드 의존성의 저작권 표기는 licenses 폴더에 있습니다. 무보증 소프트웨어입니다.

usvfs - User-Space Virtual File System, Copyright (C) Sebastian Herbord
Copyright (C) 2015-2024 Sebastian Herbord, ModOrganizer2 Team
[USVFS 저장소](https://github.com/ModOrganizer2/usvfs)
