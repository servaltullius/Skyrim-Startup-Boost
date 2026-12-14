# USVFS Lookup tkl.2

2026-12-12 · Windows x64 · MO2 2.5.2 · Faster USVFS 0.5.7.2-pr99-alpha.9 기반 실험판

기반 코드는 [Illustar0/usvfs](https://github.com/Illustar0/usvfs/tree/5f803d57295c6e485ca094e225b4bc03ab18d48a)다. 공식 배포판과 구분하도록 버전에 `-tkl.2`를 추가했다.

## 적용 범위

- 이전 tkl.1의 대형 파일 트리 초기 크기 256 MiB와 경로 삽입 개선을 유지한다. 첫 할당이 실패하면 4 MiB로 재시도한다. 작은 팩은 초기 할당 요청이 최대 252 MiB 늘어날 수 있다.
- 새 변경은 드라이브 문자가 붙은 절대 경로의 조회다. 트리 검색 한 건에 경로를 한 번 변환하고 폴더와 파일 이름은 원문을 참조한다. 기존 이름 비교와 트리 저장 형식을 유지한다. 상대 경로, UNC 등 다른 루트 형식은 기존 순회 코드를 사용한다.
- 전체 모드팩을 닫았다가 켜는 시간과 경로만 반복 조회하는 시간을 구분해야 한다. 폴더마다 다른 파일이 생길 수 있어 조회 결과 자체를 캐시하지 않는다.
- 이 빌드는 대형 팩에서의 실험용이다. MO2 인스턴스 단위로 영향을 주므로 다른 프로필·도구와의 호환성이 모두 확인된 것은 아니다. 상시 사용 전에 원본을 보관한다.

## 시험과 복원

1. 게임, 도구와 MO2를 모두 닫는다. 공용 인스턴스는 다른 실행과 겹치지 않아야 한다.
2. `ModOrganizer.exe` 옆의 `usvfs_x64.dll`을 별도 위치에 백업한다. 시험한 원본은 SHA-256 `46A8E02B9CBD61467B7838EA742AD8D8BA048CBAF50F03CAF867665A20790CC1`이다. 다르면 이 교체 절차를 사용하지 않는다.
3. 압축 파일 속 `manual/usvfs_x64.dll` 한 개만 MO2 폴더에 둔다. x86 DLL은 유지한다. MO2의 모드 설치 기능, Data 폴더 또는 SKSE 폴더로 넣지 않는다. KID와 CRC는 별도 파일이며 이 ZIP에는 없다.
4. 같은 SKSE 바로가기를 실행한다. 해당 USVFS 로그에서 MO2와 SkyrimSE 양쪽이 tkl.2를 불러왔는지 확인한다. 파일 누락이나 이상이 있으면 저장을 피하고 종료한다.
5. 시험을 마치면 모두 닫고 시험 DLL을 회수한 뒤 저장해 둔 원본을 돌려놓고 해시를 대조한다.

## 빌드

압축을 푼 `source`에서 Visual Studio x64 Developer PowerShell과 Windows SDK, Git, Ninja, CMake, vcpkg를 사용한다. vcpkg에 필요한 패키지가 없으면 의존성을 내려받는다.

```powershell
cmake -S usvfs -B out -G Ninja "-DCMAKE_TOOLCHAIN_FILE=$HOME/vcpkg/scripts/buildsystems/vcpkg.cmake" -DVCPKG_TARGET_TRIPLET=x64-windows-static-md -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF -DUSVFS_BUILD_BENCHMARKS=OFF "-DCMAKE_CXX_FLAGS=/DWIN32 /D_WINDOWS /EHsc /utf-8 /bigobj" "-DUSVFS_LOOKUP_TEST=$PWD/startup/lookup"
cmake --build out --target tree_lookup usvfs_dll -j 3
```

DLL 출력은 `usvfs/lib`다. `out/tree_lookup.exe`는 UTF-8로 기록한 탭 구분 파일을 인수로 받는다. 각 행은 D 또는 F, 가상 대상 경로, 원본 경로이고 줄 끝은 LF다. 검사용 실행 파일은 메모리에서만 트리를 구성한다. 작업 폴더의 `startup/lookup/prepare_lookup.py`와 `measure.py`는 각각 이전 ZIP에서 수정 소스를 만들고, `.local/lookupBuild` 안의 비교 프로그램으로 여러 번 측정하는 용도다.

USVFS © 2015–2024 Sebastian Herbord, ModOrganizer2 Team 및 기여자. 수정 코드와 시험 소스도 GPL v3 이상이다. 라이선스 전문은 `LICENSE`, 관련 고지는 `licenses`와 `source/usvfs/licenses`에 있다.
