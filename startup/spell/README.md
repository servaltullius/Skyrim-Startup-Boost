# Spell Absorption Rework 시작 시간 단축 시험판

**현재 TKL 시험 프로필에서 사용한 주문 설정 전용이다.** [결과와 한계](../../verification/io/RESULTS.md) · [로컬 MO2 ZIP](../../dist/SpellAbsorptionRework-Startup-Test-7702418C-MO2.zip) · [검증된 파일 해시](../../verification/io/package.json)

## 적용 범위

기존 모드의 `SKSE/Plugins/SkyPatcher/spell/SpellAbsorptionRework/SpellAbsorptionRework.ini` 한 파일만 가린다. 첫 두 줄은 기존 효과를 추가하는 순서를 유지한다. 마지막 네 줄은 특정 키워드의 존재 여부 양쪽을 포함해 같은 플래그를 반복 설정한다. 이 네 줄만 `setFlags=noabsorb` 한 줄로 합쳤다. 스크롤과 인챈트는 변경하지 않는다.

- 시험 환경은 Skyrim SE 1.6.1170, SkyPatcher 6.4.1.0, 기존 Spell Absorption Rework와 해당 모드팩의 KID 규칙이다. 시험용 KID DLL과 계측 도구는 ZIP에 들어 있지 않다. 기존 원본 KID DLL 조합은 이번 비교 대상에서 제외했다.
- 원본 주문 INI의 SHA-256이 **0468125A854AB13A485D9876A5037EEC677537D86ED15842A003F05BCBBB75CD**일 때만 사용한다. 원본에 대응하는 필터가 없거나 다른 버전·사용자 설정인 경우 적용하지 않는다. ZIP 자체에 버전 검사 기능은 없다. 주문 전체에 영향을 줄 수 있어 독립 모드로 쓰면 안 된다.
- MO2에서 적용할 경우 원본 모드와 플러그인을 유지한다. ZIP을 별도 모드로 설치하고 시험할 프로필에서만 활성화한다. 왼쪽 목록에서 원본보다 높은 우선순위를 주고 위 경로의 최종 제공자가 시험판인지 확인한다. 다른 모드나 overwrite가 덮어쓰는 경우 기존 파일을 지우지 않는다.
- 게임을 완전히 종료한 뒤 시험판만 끄면 원래 설정을 사용한다. 원본을 업데이트하거나 제거할 때도 먼저 시험판을 끈다. 세이브 호환성은 장기 검증하지 않았다. 로컬 시험은 저장하지 않고 종료했다.

## 재생성과 확인

[패키지 생성기](make_zip.py)는 지정한 로컬 INI의 해시와 플래그 규칙, 결과 해시를 확인한다. 다른 원본이나 기존 출력 파일은 덮어쓰지 않는다. 프로젝트 루트에서 실행한다.

```powershell
python -X utf8 startup/spell/make_zip.py .local/ioTrial/spell/original.ini .local/SpellAbsorptionRework-check.zip
python -X utf8 -m unittest discover -s tests -p "test_*.py"
```

실제 사용 시 SkyPatcher.log에서 `Spell Patcher finished in`을 비교한다. 다른 단계와 중첩되거나 시스템 부하의 영향을 받으므로 MO2부터 메뉴까지의 시간을 따로 기록한다.
