# SKSE 데이터 준비 알림 계측

[7차 실측 결과](../../verification/dispatch/RESULTS.md) · [수신자별 CSV](../../verification/dispatch/listeners.csv) · [테스트](../../tests/test_dispatch.py)

## 수집

[observe.py](observe.py)는 게임을 실행하거나 모드를 바꾸지 않는다. 실험할 때는 DevBench 공용 잠금을 획득하고 프로필을 재확인한 뒤 3차 통합판을 임시 적용했다. 매번 Start와 Probe로 소유권을 검증하고 현재 실행의 PID와 시작 시각을 담은 session.json을 준비했다. 측정 프로그램은 연결 직후인 데이터 로딩 전에 시작했다.

```powershell
python -B -X utf8 startup/dispatch/observe.py $logdir $sessionDir
```

- Windows에서 SKSE 로그에 새로 추가되는 바이트를 읽고 이전 읽기 시작과 이번 읽기 완료 시각, 누적 바이트 수를 기록한다. 접두부 해시를 종료 후 보관된 로그와 대조한다. CPU 카운터는 LoadAccel이 기록한 스레드와 게임 PID의 일치를 확인하고 읽는다. 스레드 CPU 시간은 양자화되어 있으므로 짧은 구간에서는 0이거나 경과 시간보다 조금 클 수 있다.
- [analyze.py](analyze.py)는 메시지 8의 각 전송 행 끝을 최초로 관측한 시각의 차이를 계산한다. 마지막 수신자는 완료 행까지 잰다. 중첩된 다른 종류의 알림은 현재 수신자의 시간에 포함한다. 마지막 수신자 직후 완료 행이 없거나 순서가 변하면 집계를 중단한다.
- 같은 읽기에서 관측된 연속된 두 경계는 분리하지 않는다. CSV 개별 실행 열은 이 경우 비워 둔다. 세 번 모두 두 경계의 관측 범위가 분리된 경우에만 중앙값을 보고한다. 하한과 상한은 로그를 읽은 간격에 따라 달라진다. JSON의 같은 묶음에 해당하는 `observed_ms=0`은 `same_read=true`와 함께 해석한다. 호출 자체가 무료였다는 뜻은 아니다.
- 별도 실행에만 [기존 CPU 계측기](../perf/StartupProfile.cpp)를 사용했다. 0.5초 단위 표본 묶음을 해당 계측기가 데이터 준비 메시지를 받는 경계에 맞추고 앞뒤로 30밀리초 여유를 두었다. 가능한 시작 시각의 범위 전체에서 한 수신자에 들어오는 묶음만 `diagnostic.cpu_windows`에 반영한다. 이는 관측에 근거한 추정이다. [symbols.py](symbols.py)는 입력 준비 이후 로딩 스레드에서 선택한 네 DLL의 표본을 로컬 PDB로 함수 이름에 연결한다. 함수별 표본의 집계 대상은 특정 수신 구간보다 넓다.

## 로컬 재집계

루트의 `.local/dispatchTrial`과 이전 통합판의 검증 자료가 필요하다. sample1~3은 속도 측정, profile1은 별도 진단이다. 각 실행에는 세션 정보, arrival.json, 종료 후 보관한 로그와 메뉴 확인 자료가 있다. 아래 명령은 실게임을 시작하지 않는다.

```powershell
python -B -X utf8 startup/dispatch/analyze.py
python -B -X utf8 -m unittest discover -s tests -p 'test_*.py' -q
```

함수별 표본을 다시 만들려면 llvm-symbolizer가 있는 x64 MSVC 개발자 셸에서 `python -B -X utf8 startup/dispatch/symbols.py @watched`를 실행한다. `$watched`는 당시 houseCARL로 확인한 wheeler.dll, Modex.dll, po3_PhotoMode.dll, po3_FloatingSubtitles.dll의 실제 경로 배열이다. 각 DLL과 같은 폴더의 PDB가 기록된 SHA-256과 일치해야 한다. 게임 파일과 PDB는 결과물에 포함하지 않았다.

