# 133차 · 실행 폴더 복제와 규칙 파일 사전 처리 검토

**현재 G 드라이브에는 전체 팩을 독립적으로 복사할 여유가 없다.** 여섯 종류의 설정 파일을 일괄 처리하면 수초가 줄어든다는 가정도 지금까지의 관측으로 지지하기 어렵다. 두 구상을 확인하기 위해 설치본이나 플러그인 순서를 변경하지 않았다.

## 실행 폴더를 따로 만드는 경우

- Antigravity의 Gemini 4 Neon XHigh에 한 차례 독립 검토를 추가 요청했다. 익명 구간 집계와 제약만 제공했다. 두 제안의 예상 범위인 3~7초와 3~8초는 측정값에서 제외했다.
- MO2 2.5.2에서 [설치 목록을 다시 만들고](https://github.com/ModOrganizer2/modorganizer/blob/v2.5.2/src/modinfo.cpp#L216-L232) 개별 모드마다 [설정 읽기를 요청한다](https://github.com/ModOrganizer2/modorganizer/blob/v2.5.2/src/modinforegular.cpp#L28-L47). [기존 목록 캐시](../earlyViews/RESULTS.md)를 써도 이 처리는 남아 있다. 프로필을 새로 반영하고 Root Builder와 MO2의 실행 전후 처리를 유지해야 한다.
- [첫 집계](inputs.json)와 [반복 집계](recheck.json)에서 modlist의 활성 표시 4,407줄 중 빈 구분선 3개를 제외한 모드 수가 houseCARL의 4,404개와 같았다. 최초 집계의 활성 표시 수에서 빈 구분선을 별도로 분류해 두 보고서에 표시했다. 두 번의 경로·소속 순위·길이·수정 시각 확인값과 합계가 일치했다. 파일 내용을 해시하지 않았다.
- [읽기 전용 계산](../../startup/footprint/census.py)은 overwrite, 활성 모드, Stock Game의 Data 순으로 중복 위치를 한 번만 셌다. 숨김 표기, 모드의 root 폴더, 공급자 정보 파일을 제외했다. MO2 플러그인이 만드는 모든 가상 경로를 재현한 값은 아니다. 279,152건 중 21,057건이 겹쳤다. 결과는 258,095개 405.626GiB다. 같은 시점의 여유 289.419GiB보다 116.207GiB가량 크다. 활성 BSA와 DDS만 292.850GiB다.
- [MO2 Hardlink Builder](https://github.com/dikoharyadhanto/MO2_Hardlink_Builder)처럼 하드링크로 만들면 용량을 줄일 수 있다. 다만 [한 쪽을 수정하면 다른 경로에도 반영된다](https://learn.microsoft.com/en-us/windows/win32/fileio/hard-links-and-junctions). G 드라이브는 NTFS이고 [블록 공유 후 쓰기 분리 지원 표시](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getvolumeinformationw)가 꺼져 있다. [ReFS의 블록 복제](https://learn.microsoft.com/en-us/windows-server/storage/refs/block-cloning)는 같은 ReFS 볼륨이 필요하다. 원본과 쓰기를 공유하는 실행 폴더는 만들지 않았다.

## 실제 규칙 처리 비용

[houseCARL 경로 집계](providers.json)와 물리 목록이 여섯 종류 모두 일치했다. OAR JSON 3,790개, KID 357개, SPID 164개, BOS 164개, FLM 65개, SkyPatcher 38개로 총 18,616,577바이트다. 이 수는 파일명과 경로에 따른 후보 수이며 실제로 열린 파일 수와 다를 수 있다.

[132차 B3~B8 분석](timing.json)은 매번 메뉴 직전까지만 포함했다. 아래 열은 범위가 서로 다르다. 합산하거나 모두 없앨 수 있다고 가정하지 않는다.

| 관측 위치 | 6회 평균 |
|---|---:|
| KID의 INI 시작 표시 → HOOKS 표시 | 77.7ms |
| KID의 폼 조회 | 261.0ms |
| KID 키워드 적용 | 731.3ms |
| OAR의 Parsing 표시 합계 | 255.7ms |
| OAR의 Total 표시 합계 | 781.7ms |
| SkyPatcher의 첫 설정 파일 로그 → 마지막 로그 | 7.5ms |
| SkyPatcher의 데이터 처리 전체 보고 | 1,065.8ms |

SkyPatcher의 7.5ms는 양 끝의 로그 사이 시간으로 파일별 해석 전체 시간이 아니다. [분석 코드](../../startup/footprint/timing.py)는 SKSE가 알림을 보낸 시각도 대조한다. 인접한 알림 여러 개가 함께 기록되는 일이 있어 BOS·FLM처럼 0에 가까운 표시는 실제 처리 비용을 의미하지 않는다.

ClibUtil의 파일 선택은 확장자를 소문자 .ini와 정확히 대조한다. KID 후보 중 대문자 .INI 하나가 빠져 실제 입력은 356개다. 기존 팩 A1·A2, 128차 B8과 132차 전체 8번에서 356개 파일 순서와 OAR이 해석에 실패한 두 파일의 진단 내용이 같다. 파일명이나 내용을 바꾸지 않았다. 정적 플러그인으로 바꾸면 조건과 적용 시점이 달라질 수 있어 기존 적용 순서를 유지한다.

132차 B6과 B8에서 알림 한 묶음이 평소 34ms 수준에서 670ms와 847ms로 늘었다. 여기에 BlockCancelFix와 CalamityAffixes가 함께 잡혔다. B8의 별도 모드 로그에는 설정 처리 중 820ms 간격이 보였고 해당 묶음의 로더 CPU 시간은 31.25ms였다. B6은 CPU 시간이 671.875ms였다. 대기의 원인을 특정하지 않았다. [작업일지](../../작업일지.md)
