# 94차 · 플러그인이 제공한 기호로 CPU 표본 확인

**Engine Fixes에서 데이터 로더가 실행한 폼 조회와 해시표 확장을 다음 시험 대상으로 골랐다.** 설치된 DLL 13개와 그 옆의 PDB 파일을 비교했다. 메모리 할당기 변경과 플러그인 비활성화는 하지 않았다. 이 조사에는 새로운 실행 시간 기록이 없다.

| 진행 담당 스레드에서 확인한 함수 | 86차 B6 | 86차 B7 | 90차 B6 |
|---|---:|---:|---:|
| Engine Fixes의 TESForm 해시표 lookup | 726 | 669 | 722 |
| 같은 표의 rehash_bucket | 103 | 108 | 117 |
| Community Shaders의 Widget::CacheFormData | 672 | 668 | 683 |
| Photo Mode의 DirectX::LoadFromWICFile | 573 | 579 | 579 |
| SkyPatcher의 GetFormFromIdentifier | 470 | 475 | 463 |
| Wheeler의 Texture::load_texture_from_file | 425 | 438 | 430 |
| Wheeler의 nsvgRasterize | 385 | 408 | 401 |

- 기존 SKSE 플러그인과 같은 제공처에서 DLL, PDB를 읽었다. 13개 모두 CodeView GUID와 Age가 일치했다. 세 진단 파일에서 게임 시작 시각과 PID를 확인하고 이미지 크기와 이름을 대조했다. 당시 이 13개 파일 전체의 SHA-256을 개별 기록한 자료는 없어 완전히 같은 바이너리였다고 보증하지 않는다. 현재 파일의 해시는 [분석 결과](samples.json)에 있다.
- [분석 코드](../../startup/stacks/plugin_symbols.py)는 각 표본에서 선택한 13개 중 가장 안쪽의 모듈 한 곳을 고른다. 표에는 그 모듈에서 만난 첫 함수가 표시된다. 호출한 운영체제와 그래픽 라이브러리의 작업을 포함할 수 있다. 엔진 초기화나 모드 콜백 전체 길이, 호출 횟수, 개선 가능한 초 단위 시간이 아니다. 진행 담당 스레드와 다른 스레드도 분리했다. Engine Fixes는 로더 등장부터 첫 알림 전, 다른 표 항목은 첫 알림부터 메뉴까지 집계했다.
- 처음 분석에서는 중첩된 C++ 형식 이름에 포함된 괄호를 함수 인자의 시작으로 잘못 인식했다. 이름 해석을 고치고 폼과 원거리 나무 참조의 표가 섞이지 않게 값 형식을 구분했다. 수정 후 표본 세 벌을 재집계했다. [단위 시험](../../tests/test_plugin_symbols.py)에서 두 표 구분과 중복 집계·경로 입력을 검사한다.
- [Engine Fixes 7.0.20의 폼 캐시 소스](https://github.com/aers/EngineFixesSkyrim64/blob/af982b0b57d8d8935686faaf1f8c49508baf0bd1/src/patches/form_caching.h)에서 조회 실패 시 원래 엔진 표 재조회, 등록·교체·제거와 초기화, 원거리 나무 참조 무효화를 확인했다. 이 동작을 유지하면서 표를 바꾸는 실험을 별도 빌드에서 진행한다. 기존 게임 파일과 설정은 보존한다.

[이전 CPU 구간 분리](../activity/RESULTS.md) · [작업일지](../../작업일지.md)
