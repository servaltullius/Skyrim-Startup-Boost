# Skyrim 시작 시 디렉터리 중복 열기 줄이기

TKL - MUNG ADDON - SPS Test에서 검증하는 **로컬 시험판**이다. MO2 2.5.2와 Skyrim SE 1.6.1170, SKSE, 해당 버전 Address Library, Faster USVFS 0.5.7.2-pr99-alpha.9를 사용했다. 다른 환경이나 장시간 플레이는 미검증이다.

## 적용 범위와 복구

- 바깥쪽 ZIP에는 MO2 프로그램용 파일과 별도로 설치하는 SKSE 모드 ZIP이 함께 있다. 바깥쪽 ZIP 전체를 MO2 모드로 설치하면 안 된다.
- 공유 인스턴스를 사용한다면 다른 사용자와 시험이 없는 시점에 진행한다. MO2와 게임, 해당 인스턴스로 실행한 다른 프로그램을 모두 종료한다.
- ModOrganizer.exe 옆의 usvfs_x64.dll은 여러 프로필과 실행 도구에 공통이다. 이 환경에서 확인한 원본 SHA-256은 46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1이다. 버전이나 해시가 다르면 이 시험판의 검증 범위를 벗어난다.
- 원본을 별도 폴더에 그대로 백업하고 해시를 확인한 뒤 manual/usvfs_x64.dll만 원본 위치에 둔다. x86 DLL은 그대로 유지한다. 이전 tkl.1 및 tkl.2의 변경이 들어 있는 시험판이다.
- 안쪽 StartupScan-SKSE-MO2.zip을 별도 모드로 설치해 시험 프로필에서만 활성화한다. SKSE/Plugins/SkyrimLoadTrace.dll 파일을 포함한다. 같은 파일명을 쓰는 INI 시험판이나 다른 계측판과 동시에 쓰지 않는다.
- 게임 시작 후 현 세션의 usvfs 로그에서 버전 끝의 tkl.2-scan3을, SkyrimLoadTrace.log에서 DIR1의 모드 3과 ENDDIR을 확인한다. 진단 결과는 경로명과 파일 내용 대신 집계와 지문만 기록한다.
- 복구하려면 MO2에서 SKSE 시험 모드를 끈 뒤 MO2와 관련 프로세스를 모두 종료한다. 시험 DLL을 회수하고 원본 x64 파일을 복귀시킨 다음 원본 해시를 확인한다. SKSE 모드만 끄면 시작 시 목록 재사용은 멈추지만 MO2의 공통 DLL은 계속 시험판이다.

## 동작과 검증

Faster USVFS의 가상 폴더 목록 처리에서 실제 폴더 조회 중 이미 받은 레코드를 같은 검색에 한해 쓴다. SKSE가 kPostPostLoad와 kInputLoaded 사이에 켜는 게임 메인 스레드의 5개 리소스 트리만 대상이다. MESHES, TEXTURES, SOUND, INTERFACE, MUSIC을 확인한다. 전체 시작 시간은 MO2 실행부터 메뉴가 열릴 때까지다.

1. 가상 폴더를 열 때 USVFS가 성공적으로 사용한 원본 경로를 해당 핸들의 기존 경로 정보와 함께 보관한다. 폴더를 닫으면 이 정보도 기존 추적 정보와 함께 정리된다.
2. 물리적인 Data 경로가 없어 점 항목만 사용하던 검색이 대상이다. 디렉터리 열거 결과에서 두 번째 점 항목 뒤에 이미 담긴 레코드를 사용한다. 다른 패턴, 단일 항목 요청, 빈 결과는 제외한다.
3. 경로 앞의 Windows 표기 차이만 정리한다. 같은 드라이브에서 대소문자까지 전체 경로가 일치해야 한다. 한 원본 폴더에서 가져올 이름을 모두 찾은 경우에만 그 폴더의 재개방을 생략한다. 레코드에는 원래의 크기와 속성 등이 들어 있으며 최종 출력 순서, 이름 변경, 중복 제거는 기존 코드가 맡는다.
4. 누락, 긴 목록, 이름이나 정보 형식 불일치가 있으면 원래 방식으로 읽는다. 같은 열거가 진행되는 동안 디렉터리 내용을 외부에서 바꾼 경우는 시험하지 않았다. 검색과 실행 사이에 결과를 캐시하지 않는다.

## 로컬 재현

- 기반 소스는 Illustar0/usvfs의 5f803d57295c6e485ca094e225b4bc03ab18d48a에서 분기한 로컬 tkl.2다. 기존 MO2 플러그인의 공식 릴리스가 아니다.
- 개발 폴더에서 startup/scan/build.ps1 -Mode 3 -Vcpkg 경로로 USVFS를 빌드한다. 기존 tkl.2 소스 ZIP과 lookupBuild의 설치된 의존성을 사용한다. 배포용 압축을 푼 폴더에서는 source/usvfs 아래가 변경을 반영한 최종 소스다. Windows x64 MSVC, CMake와 Ninja, vcpkg의 x64-windows-static-md 트리플릿을 사용했다.
- SKSE는 startup/trace/build-msvc.ps1의 -ScanTrial 옵션을 사용했다. 빌드할 때 CommonLibSSE-NG, DirectXMath, DirectXTK, spdlog 경로가 필요하다. 로컬 시험판의 소스와 의존성 표기는 source와 licenses에 있다.
- 0은 tkl.2에 집계만 넣은 대조군이다. 1은 Windows 경로를 추가로 질의해 느려진 폐기 실험이다. 2는 MO2가 이미 사용한 원본 경로를 쓰고, 3은 같은 방식에서 기존 내보내기 번호를 보존한다.
- 기록 분석은 python -X utf8 startup/scan/summary.py 실행폴더들 --output 결과.json으로 한다. 첫 폴더가 대조군이어야 한다. 시스템 부하가 다를 수 있어 전체 실행 시간과 계측한 목록 처리 시간을 따로 해석한다.


이번 자료의 비교 명령은 python -X utf8 startup/scan/pairs.py .local/dirScanTrial --output verification/scan/comparison.json 이다. 세이브를 로드한 시점 전후의 대조군을 각각 해당 시점의 시험판과 따로 비교한다. 세이브 전후에 달라진 메타데이터는 결과 JSON에 그대로 남긴다. 같은 조건 안에서 이름이나 순서, 검사한 메타데이터가 다르면 패키지를 생성하지 않는다.

