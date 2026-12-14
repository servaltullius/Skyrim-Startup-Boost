# USVFS Tree tkl.1 대형 모드팩용 시험판

2026-12-12 · Windows x64 · MO2 2.5.2 · Faster USVFS 0.5.7.2-pr99-alpha.9 기반

MO2의 가상 파일 목록 생성 시간을 줄이는 실험이다. 메인 메뉴의 속도는 게임 데이터 로드와 다른 플러그인에도 영향을 받는다. 10초 실행을 보장하지 않는다. 각 실행 기록과 한계는 작업 폴더의 `verification/mo2/RESULTS.md`에 별도로 기록한다.

## 변경점과 범위

- [Illustar0/usvfs의 alpha.9 원본](https://github.com/Illustar0/usvfs/tree/5f803d57295c6e485ca094e225b4bc03ab18d48a)에서 분기했다. 버전에 `-tkl.1`을 추가했다. 원 프로젝트의 공식 배포판과 구분해야 한다.
- 순방향 파일 트리의 초기 공유 메모리를 4 MiB에서 256 MiB로 바꿨다. 먼저 큰 공간을 할당하다 실패하면 4 MiB로 한 번 다시 시도한다. 문제가 생길 경우의 경로는 실제로 강제 재현하지 않았다. 역방향 트리의 초기 크기와 이후 확장 방식은 그대로다.
- 폴더별로 경로를 복사해서 다음 성분을 확인하던 코드를 바꿨다. 현재 성분의 뷰를 보관하고 같은 문자열 안에서 한 번 이동한다. 덮어쓰기 순서와 트리 구조를 유지한다.
- 파일 수가 적어도 첫 할당에 최대 252 MiB의 추가 공간이 필요할 수 있다. 공유 메모리 크기와 실제 사용 중인 물리 RAM은 다르다. 메모리가 부족한 환경이나 작은 팩에서는 권장하지 않는다.
- MO2 루트의 x64 파일 하나가 대상이다. 교체 중 해당 인스턴스의 다른 프로필과 실행 도구도 영향을 받을 수 있다. 게임 실행 파일, x86판, SKSE 플러그인과 저장 파일은 패키지에 없다.

## 수동 시험과 원상복구

1. MO2와 그 인스턴스에서 연 모든 프로그램을 종료한다. 공유 인스턴스에서는 다른 시험과 겹치지 않게 한다.
2. `ModOrganizer.exe` 옆의 `usvfs_x64.dll`이 위 버전인지 확인한다. 이번 시험 원본의 SHA-256은 `46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1`이다. 원본을 별도 위치에 백업하고 해시를 확인한다. 다른 버전이나 이미 수정된 파일이면 여기서 멈춘다.
3. ZIP에서 `manual/usvfs_x64.dll` 하나만 같은 위치에 둔다. MO2의 모드 설치 버튼이나 게임 Data 폴더를 사용하지 않는다. 원본 x86 파일을 유지한다.
4. 같은 프로필과 SKSE 바로가기로 실행한다. MO2 logs의 해당 usvfs 로그에서 MO2와 게임 양쪽의 버전이 `0.5.7.2-pr99-alpha.9-tkl.1`인지 확인한다. 예기치 않은 경고나 파일 누락이 있으면 저장하지 않고 종료한다.
5. 시험 후 프로세스를 모두 종료하고 시험 DLL을 회수한다. 백업한 원본을 제자리에 돌리고 SHA-256을 확인한다.

## 재현 방법

x64 Visual Studio Developer PowerShell, Windows SDK, CMake, Ninja, Git, Python 3.12 이상과 설치된 vcpkg가 필요하다. 이 프로젝트 루트에서 다음을 실행하면 원본을 별도 폴더에 받아 고정 커밋과 변경 전 내용을 검사한 뒤 빌드한다. MO2에 설치하는 단계는 없다. 입력 경로 목록에는 로컬 파일명이 들어가므로 외부로 공유하지 않는다.

```powershell
.\startup\mo2\build.ps1 -Vcpkg "$HOME\vcpkg"
python -X utf8 startup/mo2/inventory.py 'G:\TAKEALOOK' 'TKL - MUNG ADDON - SPS Test' .local/replay-new/paths.tsv
python -X utf8 startup/mo2/replay.py .local/replay-new/paths.tsv .local/replay-new/summary.json
```

ZIP의 `source/usvfs`에는 이 DLL의 수정된 전체 프로젝트와 원본 비교용 헤더가 있다. 압축을 푼 뒤 `source` 안에서 다음 명령으로 동봉된 소스를 직접 빌드할 수도 있다. vcpkg가 의존성을 내려받을 수 있어야 한다. `package.py`는 작업 폴더에서 사용하는 포장 검사 도구로, 별도 Python 패키지 pefile이 필요하다.

```powershell
cmake -S usvfs -B out -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$HOME/vcpkg/scripts/buildsystems/vcpkg.cmake" -DVCPKG_TARGET_TRIPLET=x64-windows-static-md -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DUSVFS_BUILD_BENCHMARKS=OFF "-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /bigobj" "-DUSVFS_TREE_TRIAL=$PWD/startup/mo2"
cmake --build out --target usvfs_dll tree_stock tree_candidate -j 4
```

재생기는 작업 폴더의 `.local/vfsBuild`에서 비교 실행 파일을 찾는다. 입력은 활성 모드와 overwrite의 폴더, 파일 경로 순서다. MO2가 실제로 만든 매핑 전체를 기록한 자료와는 차이가 있다. 게임 파일의 내용과 BSA 내부를 읽지 않는다. 트리 생성과 삽입에 걸린 시간을 재고, 타이머를 정지한 뒤 트리의 자식 수, 플래그, 이름, 연결 경로를 순서대로 직렬화해 SHA-256을 비교한다.

## 저작권

USVFS © 2015–2024 Sebastian Herbord, ModOrganizer2 Team 및 기여자. 동봉한 수정판과 시험 코드에는 GNU GPL v3 이상을 적용한다. 원본 고지와 전문은 `LICENSE`, 의존성 고지는 `licenses`와 `source/usvfs/licenses`에 있다. 변경일은 2026-12-12이다.
