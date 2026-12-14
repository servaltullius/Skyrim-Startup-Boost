# SkyrimStartupPixels

Skyrim SE Steam 1.6.1170의 시험용 SKSE 모듈이다. [호출자 확인 자료](../../verification/pixels/caller-check.json)에 기록된 Wheeler 빌드에서 SVG 변환 중 단색 혼합과 알파 보정 단계를 최적화한다. 원본 SVG와 생성되는 텍스처의 크기를 그대로 유지한다. 다른 아이콘이나 렌더러용 범용 캐시는 제공하지 않는다.

- [StartupPixels.cpp](StartupPixels.cpp)는 로드된 모듈, 두 함수의 바이트, 호출 대상, 런타임을 확인한다. `SkyrimStartupPixels.audit`와 `SkyrimStartupPixels.fast` 중 정확히 하나가 DLL과 함께 가상 Data/SKSE/Plugins에 있어야 한다.
- 감사 모드에서는 전체 출력 버퍼를 별도로 계산하고 원래 결과를 사용한다. 빠른 모드에서도 초반과 주기적인 표본에 대해 원래 함수를 호출한다. 차이나 메모리 할당 실패가 있으면 그 실행에서 추가 가속을 중단한다.
- [SvgPixels.h](SvgPixels.h)는 정수 연산과 SSE2를 쓴다. 원본이 처리하는 그라디언트, 다른 스레드, 예외적인 크기와 행 간격은 그대로 전달한다. 작동 범위는 데이터 준비부터 첫 메인 메뉴 열림까지다.
- `startup/trace/build-msvc.ps1`의 `-StartupPixels` 옵션으로 빌드한다. `tests/SvgPixels.cpp`는 독립 C++20 시험이다. `python -B -m unittest discover -s tests -p "test_pixels.py"`로 로그 판정을 시험한다.
- [실제 비교와 한계](../../verification/pixels/RESULTS.md)를 확인한다. 이 모듈은 해당 DLL이 있는 팩에서만 검증했다.

렌더링 순서와 정수 반올림은 [Wheeler의 로더](https://github.com/D7ry/wheeler/blob/5124a10a24a841886fa3a16510764325f37c69f8/src/bin/Rendering/TextureManager.cpp) 및 [NanoSVG 렌더러](https://github.com/D7ry/wheeler/blob/5124a10a24a841886fa3a16510764325f37c69f8/src/include/lib/nanosvgrast.h)와 대조했다.
