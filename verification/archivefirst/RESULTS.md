# 134차 · 처음 여는 BSA의 목록 읽기

**압축 항목 4,096개를 넣은 합성 BSA에서 첫 열거는 기존 92.067ms, 새 리더 4.454ms였다.** [같은 파일을 앞뒤로 바꿔 측정한 네 쌍](run.json) 모두 단축됐다. 기존 게임의 실행 기록과 분리한 수치다.

| 측정 | 기존 평균 | 새 리더 평균 | 기존 중앙값 | 새 리더 중앙값 |
|---|---:|---:|---:|---:|
| 새 파일 첫 열거 | 92.067ms | 4.454ms | 85.710ms | 4.084ms |
| 같은 파일을 다음 프로세스에서 다시 열거 | 6.005ms | 0.307ms | 5.999ms | 0.258ms |

[시험 파일 생성기](../../tests/ArchiveFixture.cpp)는 정해진 난수와 rsm-bsa 쓰기 API로 매번 동일한 v105 아카이브를 새 경로에 만든다. 압축 항목 하나의 원래 크기는 32,768바이트다. 생성 과정에서 운영체제의 일반 파일 캐시를 미리 채우는 영향을 줄이려고 [비버퍼링 쓰기](https://learn.microsoft.com/en-us/windows/win32/fileio/file-buffering)를 썼다. 64KiB 정렬로 끝을 채우면 134,479,872바이트다. 운영체제 캐시를 비우거나 다른 프로그램을 종료하지 않았다. SSD 자체 캐시와 운영체제 선읽기는 통제하지 않았다.

[시험 절차](../../startup/archivefirst/measure.py)는 매회 별도 프로세스에서 같은 방식으로 연속 두 번 열거한 뒤 모든 위치와 크기를 재검사하고 한 파일을 풀어 비교한다. 여덟 아카이브의 내용 해시와 목록 지문이 모두 일치했으며 일회용 파일은 남기지 않았다. [빌드](../../startup/bsaindex/Build-Benchmark.ps1)에서 새 출력 경로를 정하고 measure.py에 폴더 이름과 새 JSON 경로를 넘기면 된다.

[132차](../bsaindex/RESULTS.md)에서 관측한 분류 캐시가 있는 게임보다 압축 파일 비중이 높다. 매번 2,008개를 여는 실제 팩의 총 실행 단축량으로 외삽하지 않는다. 이 시험이 설명하는 부분은 목록 작업이 본문에 접근하지 않을 때의 차이다.

[NextGen Disk Cache](https://github.com/SenjuWoo/NextGen-Disk-Cache#install)는 실제 읽었던 범위를 다음 기동에서 미리 읽는 별도 접근이다. 설치 지침상 현재 팩의 Disk Cache Enabler와 함께 쓰지 않는다. houseCARL로 현재 구성을 확인했다. 시험에 사용한 [Faster Save and Startup Loading](https://github.com/theosw/FasterSaveAndStartupLoading)도 B4에서 플러그인과 일부 기본 파일 2,708개 1,108.16MiB를 미리 읽었다. 두 기능을 중복 설치하지 않았다. [작업일지](../../작업일지.md)
