# 모드 INI 시작 최적화 시험판

Skyrim SE 1.6.1170 x64용이다. SKSE와 이 런타임에 맞는 Address Library가 필요하다. TKL - MUNG ADDON - SPS Test에서 기존 Faster USVFS, Engine Fixes의 bINISettingCollection 사용 상태로 시험했다. 다른 모드팩이나 다른 INI 가속 플러그인과의 조합은 검증하지 않았다.

## 적용과 복귀

1. MO2에서 ZIP을 별도 모드로 설치하고 시험할 프로필에서만 켠다. 기존 모드에 합치지 않는다.
2. 이 실험에서 사용한 파일명은 SKSE/Plugins/SkyrimLoadTrace.dll이다. 같은 이름의 계측판이 있으면 동시에 쓰지 않는다. MO2와 게임 실행 파일, USVFS, 기존 INI는 교체하지 않는다.
3. SKSE로 실행한 뒤 skse64.log의 SkyrimLoadTrace 로드 성공과 SkyrimLoadTrace.log의 ENDINI 행을 확인한다. 로그에는 파일명과 시간, 결과 지문이 남는다. INI 원문은 기록하지 않는다.
4. 원래대로 돌아가려면 게임을 종료하고 MO2에서 이 모드만 끈다. 장시간 플레이나 설정 변경 중 동작은 시험하지 않았다.

## 동작 범위

게임 메인 스레드에서 SKSE의 kPostPostLoad 이후 kInputLoaded 전까지만 처리한다. 게임의 INISettingCollection에 있는 ReadAllSettings와 ReadSetting을 사용한다. 이후 호출은 원래 처리기로 넘긴다. 다른 앱의 설정 읽기에는 관여하지 않는다.

Data 바로 아래의 4 KiB 이하 ASCII INI를 매번 새로 확인한다. 숫자와 불리언 설정의 키가 대소문자 구분 없이 파일 전체에서 발견되지 않을 때만 재사용을 검토한다. 앞선 두 번의 읽기에서 같은 위치와 객체, 이름, 입력값에 대해 값이 그대로이고 반환값도 일치한 경우만 해당된다. 설정이 바뀌었거나 내용에 키가 포함되면 게임이 직접 처리한다. 파일이 없거나 읽을 수 없는 경우, 문자열, 비ASCII 파일, Skyrim.ini와 SkyrimCustom.ini도 원래 경로를 쓴다. 검사 중 파일은 읽기 공유로 열리므로 실행 중에는 모드 설정 파일을 동시에 편집하지 않는 편이 좋다.

이 검증은 게임이 반환한 결과와 설정값의 지문을 비교한다. 모든 부수 효과나 다른 모드 조합까지 보증할 수 없다. 작업 시간은 PC 부하와 프로필에 따라 달라진다. 원래 사용한 모드 이름이나 플러그인 개수에는 의존하지 않는다.

## 빌드 참고

x64 MSVC와 xmake 3, CommonLibSSE-NG를 사용했다. source.zip 안의 lib/commonlibsse-ng.zip을 lib/commonlibsse-ng에 풀면 된다. 구성 예시는 xmake f -a x64 -m releasedbg와 xmake build SkyrimLoadTrace 순서다. 검증한 DLL은 프로젝트에서 빌드한 commonlibsse-ng.lib와 startup/trace/build-msvc.ps1의 -IniFast 옵션을 사용했다. 원래 동작을 기록하는 대조군은 -IniAudit 옵션으로 빌드했다.

CommonLibSSE-NG의 리비전과 DLL SHA-256은 version.txt에 있다. 소스 저장소는 https://github.com/alandtse/CommonLibSSE-NG 이다. 플러그인 소스는 GPL-3.0-or-later로 제공하며 CommonLibSSE-NG의 예외 조항은 EXCEPTIONS.md에 있다. 로컬 시험용 자료다.

