# SkyrimChildWalk · 시작 시 플레이어 참조 등록 실험

Steam Skyrim SE 1.6.1170.0에서만 시험한 로컬 SKSE 플러그인이다. [실게임 결과](../../verification/children/RESULTS.md)를 먼저 확인한다. 기존 통합판에는 포함하지 않았다.

## 무엇을 바꿨나

플레이어를 활성화 조건의 부모로 지정한 오브젝트가 많으면 엔진은 같은 목록을 반복해서 읽는다. 항목이 하나씩 추가되고 매번 목록 끝까지 확인하면 검사 횟수는 항목 수의 제곱에 비례한다. [검색 코드](LiveWalk.h)는 **현재 목록에 있는지 매번 확인**하면서도 다음 노드의 위치를 미리 알 수 있게 한다. 총 비교 횟수의 증가율은 같다.

- [SKSE 진입점](ChildWalk.cpp)은 런타임, Address Library ID 11749 함수 앞 400바이트의 지문, ID 11596 안의 호출 명령과 목적지를 검사한다. 일치할 때 해당 호출 위치 한 곳에만 적용한다. 다른 경로와 다른 부모는 기존 엔진에서 처리한다.
- 목록의 첫 칸은 내장되어 있다. 앞에 항목을 추가하면 이전 첫 항목이 별도 노드로 이동한다. 그 노드들의 주소를 삽입 순서로 기억한다. 스레드가 목록을 쓰기 잠금으로 보호한 상태에서 현재 연결이 예상 주소와 같은지 먼저 확인한 뒤 실제 값을 읽는다. 이전 호출의 검색 결과를 재사용하지 않는다.
- 초기 데이터 로딩 중 첫 256건의 추가는 엔진에서 처리한다. 시험 모드에서 기존 목록 전체를 검사해 중복이 없을 때만 CommonLib의 목록 맨 앞에 직접 추가한다. 첫 항목과 바로 뒤 연결이 예상한 형태인지 확인한다. 중복, 빈 핸들, 다른 부모는 원본 함수를 호출한다.
- 다른 스레드 진입, 재진입, 연결이나 예상한 삽입 결과의 불일치를 감지하면 후속 최적화를 중단한다. 이미 처리한 추가를 되돌리는 기능은 없다. 플러그인이 kDataLoaded를 받으면 이후 호출은 원본으로 전달한다. 각 플러그인이 같은 메시지를 받는 시각은 다르다.
- 주소 힌트는 현재 프로세스에서만 사용한다. 게임 파일이나 세이브에 목록을 저장하지 않는다. 엔진 할당 시점의 내부 상태나 다른 플러그인의 추가 동작이 원본과 항상 같은지는 확인하지 못했다. 실행 간 전체 핸들 순서도 비교하지 않았다.

## 빌드와 재현

1. x64 MSVC 개발자 PowerShell에서 루트의 빌드에 쓰는 CommonLibSSE-NG 정적 라이브러리를 준비한다. 사용한 CommonLib 리비전은 `8ffc2b74af015f837de53cc02b0cb470a15678e4`다. [빌드 스크립트](../trace/build-msvc.ps1)에 `-CommonLibRoot`, `-DirectXMathInclude`, `-DirectXTKRoot`, `-SpdlogRoot`와 단독 옵션 `-ChildWalk`를 지정한다. 출력 위치는 `build/windows/x64/releasedbg/SkyrimChildWalk.dll`이다.
2. [C++ 단독 검사](../../tests/ChildWalk.cpp)는 게임 없이 실행한다. 루트에 `.local` 폴더를 준비한 뒤 아래 명령을 사용한다.

```powershell
cl.exe /nologo /O2 /std:c++20 /EHsc /utf-8 /Fo.local\childwalk.obj /Fe.local\childwalk.exe tests\ChildWalk.cpp
if ($LASTEXITCODE -ne 0) { throw 'compile failed' }
& .\.local\childwalk.exe
```

3. 게임 시험은 전용 프로필에서만 했다. 공용 MO2에서는 DevBench 잠금을 잡고 활성 구성과 원본 파일을 확인한 뒤 임시로 적용하고 종료 후 복원했다. 세 조건 모두 동일 DLL과 3차 통합판을 사용했다. 기본은 계측을 포함한 원본 처리다. DLL 옆에 `SkyrimChildWalk.audit`가 있으면 원본 삽입 결과와 새 검색을 대조한다. `SkyrimChildWalk.fast`만 있으면 시험 모드다. 둘 다 있으면 설치하지 않는다.
4. 이번 실험에서는 대조 실행을 먼저 검증하고 원본 1 → 시험 1 → 시험 2 → 원본 2 순으로 진행했다. 시험 2에서 메뉴 시간을 기록한 뒤 테스트 세이브를 불렀다. `SkyrimChildWalk.log`에서 CHILD1은 PID와 모드(0 원본, 1 대조, 2 시험), CHILDEND1은 등록 건수와 누적 시간, CHILDSAVE1은 세이브 로드 시 최적화 활성 여부와 누적 직접 추가 수를 기록한다.
5. [집계 스크립트](compare.py)는 프로젝트 루트에서 `python -B -X utf8 startup/children/compare.py`로 실행한다. 이 작업 공간의 `.local/childrenTrial` 원본 로그와 회수한 DLL, 기존 실험의 비교 파일이 필요하다. 게임을 시작하지 않는다. 초 단위 차이는 원본에서 시험판을 뺀 값이다.

