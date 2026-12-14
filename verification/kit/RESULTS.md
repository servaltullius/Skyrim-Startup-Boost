# 로컬 시험용 파일과 복원 도구

[49차 가속 조합과 복원 시험](../integrated/RESULTS.md) · [새 개인 시험용 ZIP](../../dist/SkyrimStartup-AE1170-Personal-49-4C8A707964.zip) · [실제 묶음을 사용한 모의 적용 시험](../../tests/test_kit_archive.py)

## 36차 기준판

[개인 시험용 ZIP](../../dist/SkyrimStartup-AE1170-Personal-F2254BB457.zip) · [사용 방법](../../startup/kit/README.md) · [SHA-256](package.json)

- 기본 tested 구성은 36차 실행에서 보관한 VFS 4개와 SKSE 쪽 20개이다. 40차 대기 옵션 2개는 별도다. 모든 구성에서 설치 파일을 바이트 단위로 원자료와 대조했다. 목표 실행 시간은 [36차의 실제 게임 비교](../reference/RESULTS.md)를 참조한다.
- 원본 게임과 모드, 개인 프로필, 로그인 정보, 세이브와 생성된 셰이더 캐시는 포함하지 않았다. 실제 적용하면 MO2 공용 파일과 overwrite가 공유되므로 다른 프로필로 전환하기 전에 복원한다. 사용자가 원본 모드를 업데이트한 경우 설치 전 해시 검사에서 멈출 수 있다.
- 별도 폴더에 압축을 풀고 실제 MO2 설치를 읽기 전용으로 확인했다. tested 24개, core 11개, vfs 4개 모두 사전 검사를 통과했다. 부분 구성의 로딩 시간은 이 결과로 알 수 없다. 자동 설치 도구로 실제 인스턴스를 상시 변경하지 않았다.
- [별도 폴더 시험](../../tests/test_startup_kit.py)에서 한글 경로, 우선순위, 옵션별 적용과 해제, 중간 오류 복구, 설치 후 변경한 파일의 보존, 원본의 NTFS 추가 데이터 및 수정 시각, 경로 이탈과 하드 링크 거절, 자동으로 갱신되는 INI 항목을 확인했다.

```powershell
python -B -X utf8 -m unittest discover -s tests -p "test_startup_kit.py"
python -B -X utf8 startup\kit\build.py
```
