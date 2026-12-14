# 107차 · 메모리 할당·반환을 요청한 코드 확인

97차 CPU 기록에서 [105차](../commonOps/RESULTS.md)가 분류한 힙 표본 2,926개와 2,716개를 재확인했다. 그중 당시 빌드 해시와 DLL·PDB 서명이 맞는 여섯 모듈에서 가장 안쪽의 함수와 컨테이너 확장을 찾았다.

| 모듈 | B6 힙 표본 | B7 힙 표본 | 그중 vector 재할당 B6 / B7 |
|---|---:|---:|---:|
| PGLite | 506 | 401 | 217 / 159 |
| USVFS | 386 | 324 | 1 / 0 |
| Modex | 96 | 100 | 27 / 28 |
| Faster Save and Startup Loading | 83 | 83 | 0 / 0 |
| Open Animation Replacer | 72 | 81 | 2 / 4 |
| Keyword Item Distributor | 41 | 41 | 3 / 4 |

- PGLite의 RecordUse 생성자에서 각각 105개와 73개가 관측됐다. 실제 레코드별 목록에서는 가변 길이 항목을 다시 복사한다. USVFS에서는 가상 파일 항목을 만들 때의 이름·경로 복사와 문자열 변환이 눈에 띄었다. VirtualEntryReader 생성자에 49개와 40개가 분류됐다.
- 표본을 한 번씩 세며 재할당은 같은 호출 경로에 관련 표준 라이브러리 함수가 보인 경우다. 최적화·인라인·이름 누락에 따라 보이지 않을 수 있다. 호출 횟수나 단축 가능 시간은 알 수 없다. 시험용 프로세스를 새로 실행하지 않았다.

[세부 집계](samples.json) · [집계기](../../startup/stacks/heap_sites.py) · [시험](../../tests/test_heap_sites.py) · [작업일지](../../작업일지.md)
