# SkyrimStartupForms

게임 시작 중 반복되는 **플러그인 이름과 로컬 FormID 변환**을 줄이는 시험용 SKSE 플러그인이다. [실게임 결과](../../verification/resolve/RESULTS.md)와 [지원 빌드](../../verification/resolve/caller-check.json)를 먼저 확인한다.

## 적용 범위

- [CheckedNames.h](CheckedNames.h)는 특정 모드명이나 주문을 고정하지 않는 C++20 구현이다. 양의 조회 결과에서 플러그인 슬롯과 전체 ID 변환을 학습한다. 처음부터 알 수 없거나 형식이 다르거나 해석에 실패한 요청, EditorID는 원래 경로를 사용한다. 조회 결과 레코드와 조회 실패는 저장하지 않는다.
- [StartupForms.cpp](StartupForms.cpp)는 Steam 1.6.1170에서 이 팩의 SkyPatcher 6.4.1 DLL 한 빌드에만 연결한다. 설치 파일 SHA-256, 현재 조회 함수 지문, 26개 호출 위치와 원래 목적지를 모두 검사한다. SPELL, ENCH, SCROLL 필터만 대상으로 삼는다. 대상이 없거나 다른 버전이면 동작하지 않는다. EXE와 SkyPatcher 파일 자체는 수정하지 않는다.
- [공개된 SkyPatcher 소스](https://github.com/Zzyxz/SkyPatcher/blob/main/utility.cpp)에는 모드별 조회를 기억하는 코드도 보인다. 이 시험에 사용한 설치본에서 관찰한 비용을 다른 버전의 예상 효과로 보지 않는다. 바뀐 DLL에 기존 주소를 적용하면 안 된다.

## 조회 규칙

최초 원본 결과, 활성 플러그인 슬롯, 실제 파일명, 라이트 여부와 엔진의 현재 FormID 조회가 일치하는 경우만 등록한다. 재사용할 때도 데이터 관리자와 슬롯·파일명·인덱스를 검증하고 TESForm의 현재 테이블을 읽는다. 새 요청은 개수 16,384개까지 저장하고 넘으면 기존 경로로 처리한다. 다른 스레드와 중첩 호출은 원본을 사용한다. 불일치나 슬롯 변경, 신규 항목 저장 실패가 있으면 그 시점부터 원본으로 돌린다.

`kInputLoaded`부터 이 DLL의 `kDataLoaded` 처리까지 작동한다. 시험 환경에서 SkyPatcher가 이 DLL보다 먼저 데이터 알림을 받는 것을 확인했다. 처리 후 임시 인덱스를 비우고 남은 호출은 원본으로 보낸다. 동일 파일 객체와 슬롯을 유지하면서 다른 플러그인이 로드 목록을 비정상적으로 다시 구성하는 환경은 검증하지 않았다.

## 실행 방법과 검증

`Data/SKSE/Plugins`에 `SkyrimStartupForms.dll`과 다음 표식 중 하나를 함께 두는 방식이다. 둘 다 없거나 둘 다 있으면 작동하지 않는다. MO2의 별도 모드로 시험하고 종료 후 그 모드만 비활성화하면 된다. 이 구성은 종전 시험에서 사용한 Spell Absorption Rework 설정 교체를 요구하지 않는다. 프로필에 타인이 만든 다른 설정이 있으면 그대로 유지한다.

- `SkyrimStartupForms.audit`는 재사용 후보를 모두 기존 조회와 비교하고 항상 기존 답을 돌려준다.
- `SkyrimStartupForms.fast`는 식별자마다 처음 8번 재사용할 때, 이후 256번째마다, 현재 조회에 결과가 없을 때 원래 경로와 비교한다. 중간에 차이를 발견하면 원본 답을 쓰고 가속을 중단한다.
- 원래 빌드 환경에 맞춘 [MSVC 도구](../trace/build-msvc.ps1)에 `-StartupForms`를 단독으로 추가해 빌드한다. [독립 테스트](../../tests/CheckedNames.cpp)는 C++20 이상과 assert 활성화가 필요하다. 분리된 시험 기록에서 `python -B startup/resolve/verify.py`를 사용하면 알림과 주문을 재집계한다. 검증용 SkyrimSpellAudit는 실제 사용 패키지에 넣지 않는다.

설치 파일의 수정이나 외부 배포는 이 시험에 포함하지 않았다. 사용자의 장기 플레이 환경과 다른 런타임은 추가 검증이 필요하다.
