# Skyrim Startup Boost · Full 1.2.4.0 RC 18 · 도우미 15

**RC 18은 MO2가 게임을 띄우는 중에 드물게 꺼지던 문제를 고칩니다.** MO2는 게임을 띄울 때 `ModOrganizer.ini`의 설정을 여러 스레드에서 함께 읽고 씁니다. 두 스레드가 겹치면 틀린 값을 읽거나 MO2가 꺼지고, MO2가 꺼지면 게임도 시작되지 않습니다. 공식 MO2 2.5.2에 있는 문제이고, RC 17까지의 MO2 가속에도 남아 있었습니다. 이제 한 번에 한 스레드만 설정을 읽고 씁니다.

두 스레드가 계속 겹치게 만든 시험에서 RC 17의 MO2는 12번 모두 실패했습니다. 11번은 틀린 값을 읽었고 한 번은 꺼졌습니다. 새 MO2는 같은 시험을 42번 모두 통과했습니다. 평소에 얼마나 자주 꺼지는지는 재지 못했습니다.

바뀐 파일은 MO2 가속의 `ModOrganizer.exe` 하나입니다. 본체 1.2.4.0과 USVFS 파일은 RC 17과 같고, 게임이 켜지는 시간을 줄이는 변경은 없습니다. **원본 `ModOrganizer.exe`를 그대로 쓰면 이 문제도 남습니다.** MO2 가속을 설치하지 않았거나, 1.7.104에서 권장하는 대로 USVFS만 바꾼 경우입니다.

FasterSaveAndStartupLoading을 따로 켜 둘 필요는 없습니다. 켜 두면 파일 읽기, 문자열, 형 변환은 그 모드가 맡고, 2.1.0에서는 Modex의 셀 목록 가속도 대부분 쉽니다. StreamCeilingFix까지 셋을 모두 켜면 2.1.0이 파일 읽기를 스스로 쉬어서, 플러그인 파일 읽기를 아무도 가속하지 않습니다. 이때는 FasterSaveAndStartupLoading을 끄세요. StreamCeilingFix가 1.0.1이나 1.0.2면 본체가 파일 읽기까지 가속합니다.

**1.5.97이나 1.6.1170에서 모드가 많다면 [CRDW](https://www.nexusmods.com/skyrimspecialedition/mods/186434)를 함께 쓰세요.** 게임은 시작할 때 Data 폴더의 파일을 하나씩 확인하는데, CRDW가 이 시간을 줄입니다. 낱개 파일이 22만 개인 1.6.1170 대형 모드팩에서 메뉴를 조작할 수 있을 때까지 CRDW가 없으면 80.4초, 있으면 58.8초였습니다. PC 한 대에서 RC 14의 본체로 한 번씩 잰 값입니다. RC 16부터는 CRDW가 없을 때의 시간도 줄이므로 차이는 이보다 작습니다. 그래도 이 모드팩에서는 CRDW를 켠 쪽이 대체로 더 빨랐습니다. 1.5.97에서는 비교하지 않았습니다. 낱개 파일이 적으면 줄어드는 시간도 작습니다. 1.5.97에는 CRDW SE, 1.6.1170에는 CRDW AE를 받으세요. 1.7.104에서는 CRDW를 쓸 수 없습니다.

CRDW를 설치한 뒤에는 `CRDW.ini`에 `ShowPopUp=b:false`와 `Mode=s:ACCELERATE`를 적으세요. 게임을 켤 때마다 폴더를 새로 읽습니다. 기본 설정은 켤 때마다 묻고, **아니요**를 고르면 저장해 둔 목록을 씁니다. 모드를 바꾼 뒤에 그렇게 하면 새 파일을 놓칠 수 있습니다.

**이전 판을 이미 설치했다면** 이 ZIP을 새 폴더에 풀고 도우미에서 기존 MO2와 프로필을 선택하세요. 기존 모드 폴더와 백업은 지우지 마세요.

- **게임 가속.** RC 17의 본체는 그대로 씁니다. RC 4부터 RC 16까지는 **설치**를 누르면 이전 본체를 끄고 새 본체를 켭니다.
- **MO2 가속.** 지금 상태에 따라 다릅니다.
  - `ModOrganizer.exe`까지 바꿔 두었다면 **MO2 가속을 새 판으로 바꾸기**가 기본으로 선택되어 있습니다. **설치**를 누르면 이 파일 하나만 새 판으로 바꿉니다. 아이콘을 바꿔 두었다면 기본 모양이 되니 새 파일에 다시 넣으세요.
  - USVFS만 바꿔 두었다면 MO2 가속은 바뀌지 않습니다. RC 17에서 왔다면 할 일이 없습니다.
  - 적용하지 않았고 RC 17에서 왔다면 **MO2 가속도 설치**가 꺼져 있습니다. 원할 때만 체크하고 **설치**를 누르세요. RC 4부터 RC 16까지는 기본으로 선택되어 있으니, 원하지 않으면 설치 전에 체크를 푸세요.

쓰던 판에 따라 아래의 것도 함께 바뀝니다.

- **RC 16까지 쓰고 있었다면** 플러그인이 많을 때 게임이 더 빨리 켜집니다. 여러 SKSE 모드와 게임은 시작할 때 Data 폴더에 있는 이름을 처음부터 끝까지 읽습니다. 본체가 이 목록을 모드용과 게임용으로 한 번씩 미리 읽어 두고 나눠 줍니다. Data 바로 아래에 이름이 7,393개 있는 1.6.1170 대형 모드팩에서 CRDW와 MO2 가속을 모두 쓰고, 두 판을 번갈아 여섯 번씩 켰습니다. MO2를 켠 뒤 메뉴를 조작할 수 있을 때까지 RC 16은 58.1~62.1초(평균 60.4초), RC 17은 56.0~60.6초(평균 58.3초)였습니다. PC 한 대의 값이고, 같은 판도 켤 때마다 4초쯤 다릅니다. 이런 모드가 없거나 플러그인이 적으면 차이도 작습니다. 1.5.97과 1.7.104는 작은 시험 구성에서 결과만 확인했습니다. [자세한 설명](Docs/RC17.md)
- **RC 15까지 쓰고 있었다면** CRDW가 없을 때 게임이 더 빨리 켜집니다. 게임은 시작할 때 Data 아래의 여덟 폴더를 훑고 파일마다 크기를 Windows에 묻는데, 본체가 앞서 읽어 두었다가 대신 답합니다. CRDW를 쓸 수 없는 1.7.104에서도 작동합니다. 낱개 파일이 22만 개인 1.6.1170 대형 모드팩에서 CRDW 없이 메뉴까지 75.0~80.1초 걸리던 것이 67.3~71.5초로 줄었습니다. PC 한 대에서 세 번씩 잰 값이고, 이때 쓴 MO2에는 배포하지 않는 파일 미리 읽기가 더 들어 있었습니다. 이미 CRDW를 쓰고 있다면 이 변경으로 달라지는 시간은 거의 없습니다. **게임이 켜지는 동안에는 모드 파일을 바꾸지 마세요.** 본체가 앞서 읽은 뒤에 바뀐 파일은 게임이 바뀌기 전의 이름이나 크기로 볼 수 있습니다.
- **RC 14까지 쓰고 있었다면** 게임이 시작 중에 꺼지던 문제가 없어집니다. RC 14에 FasterSaveAndStartupLoading 2.1.0과 Modex를 함께 쓰면 메뉴가 뜨기 전에 게임이 꺼졌습니다. 이제 두 모드를 함께 켜도 됩니다. [StreamCeilingFix](https://github.com/nicktheduke/StreamCeilingFix) 1.0.1이나 1.0.2를 함께 켜도 플러그인 파일 읽기를 가속합니다. 플러그인이 수천 개라 StreamCeilingFix를 쓰고 있다면 그대로 켜 두세요.
- **RC 13까지 쓰고 있었다면** 게임이 더 빨리 켜집니다. 플러그인 4,261개를 쓰는 1.6.1170 대형 모드팩에서, MO2를 켠 뒤 메뉴를 조작할 수 있을 때까지 66.8초 걸리던 것이 58~60초로 줄었습니다. PC 한 대에서 잰 값이고 비교 조건을 모두 맞추지는 못했습니다([잰 방법](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.3.13-rc.14/startup/suite/docs/RC14.md)). 모드가 적으면 줄어드는 시간도 작습니다. 줄인 것은 없는 파일을 찾는 확인, Steam Input이 시작되기를 기다리는 시간, 일부 플러그인이 Address Library 목록을 읽는 시간, PGLite와 Floating Subtitles가 메모리를 잡는 시간입니다. 뒤의 두 가지는 그 플러그인을 MO2로 설치했을 때만 작동합니다. 게임패드를 꽂은 상태에서는 확인하지 못했습니다. 게임패드가 잡히지 않으면 ActiveStartupSuite.ini의 [SteamInput]에서 Enabled를 0으로 바꾸고 알려 주세요.
- **RC 12까지 쓰고 있었다면** 결과 화면의 안내가 바뀝니다. 1.5.97과 1.6.1170에서 Compass Navigation Overhaul 2.2.0을 게임의 Data 폴더에 두면 시작할 때의 6초 대기가 남는데, 도우미가 그 이유를 알려 주고 MO2에 설치하라고 안내합니다. Modex, Wheeler, Photo Mode에서 여러 스레드가 겹쳐 일부만 가속한 경우는 오류가 아니라 **일부 적용**으로 표시합니다.
- **RC 11까지 쓰고 있었다면** 네 가지가 더 있습니다.
  - 1.5.97과 1.7.104에서 꺼 두었던 모드별 가속이 켜집니다. 1.5.97에서는 KID 4.1.0과 5.0.1, Modex, Photo Mode, PGLite, CRDW, SKSE Menu Framework, Race Distribution Framework, Wheeler의 아이콘입니다. 1.7.104에서는 KID 4.1.0과 5.0.1, Modex 3.0.2, Photo Mode 3.0.4, Wheeler Refined 1.3.4의 아이콘입니다. 원본과 결과를 모두 대조했고 차이는 없었습니다. 이 두 버전의 대형 모드팩에서는 아직 확인하지 못했습니다.
  - Wheeler Refined 1.3.4의 아이콘을 미리 만듭니다. 아이콘이 1,890개인 1.6.1170 대형 모드팩에서 Wheeler가 시작할 때 쓰는 시간이 3.1초에서 1.1초로 줄었습니다. 한 번씩 잰 값이고, 아이콘이 적으면 차이가 작습니다.
  - 게임의 Data 폴더에 직접 설치한 모드도 가속합니다. 전에는 SKSE가 그 폴더의 모드를 먼저 불러서 가속이 빠질 수 있었습니다. Compass Navigation Overhaul 2.2.0만 예외이고, MO2에 설치하면 대기가 없어집니다.
  - USVFS 0.5.7.2-pr99의 alpha.1부터 alpha.9까지를 모두 받습니다. 전에는 alpha.9만 받았습니다. DLL 두 개만 그 판으로 바꾼 MO2에도 설치하고, 되돌리면 쓰던 파일이 그대로 돌아옵니다.
- **RC 10까지 쓰고 있었다면** 1.6.1170에서 SKSE 2.2.6을 써도 설치할 수 있습니다. 게임 버전 때문에 막히면 화면에 지금 버전과 지원하는 버전이 나옵니다. 1.6.640처럼 지원하지 않는 버전에는 설치할 수 없습니다.
- **RC 9까지 쓰고 있었다면** 1.5.97에서 Open Animation Replacer 때문에 게임을 끌 때 나던 충돌을 막습니다. 2.3.6, 3.0.2, 3.1.5, 3.1.6, 3.2.0, 3.2.1에서 막고, 전에는 3.0.2에서만 막았습니다. Boost가 없어도 나던 충돌입니다. 막히는 것은 작은 시험 구성에서 확인했습니다. 이 모드의 이름 검색과 목록 정렬도 1.5.97에서 가속합니다. 도우미는 MO2 가속을 설치한 뒤 새 `ModOrganizer.exe`의 아이콘을 바꿔도 가속과 되돌리기를 그대로 지원합니다. 예전 `ModOrganizer.exe`를 덮어쓰면 MO2 가속이 풀리니, 아이콘은 새 파일에 넣으세요.
- **RC 8까지 쓰고 있었다면** 아이콘만 바뀐 `ModOrganizer.exe`와, 공식 파일과 달라도 버전이 맞는 `skse64_loader.exe`로 설치할 수 있습니다. MO2 가속을 설치하면 MO2 아이콘이 기본 모양으로 바뀌고, 되돌리면 원래 아이콘으로 돌아옵니다.
- **RC 7까지 쓰고 있었다면** 1.7.104에서 Compass Navigation Overhaul 2.2.0을 켜 두면 게임이 꺼지던 문제가 없어집니다. 일부 글꼴 구성에서 정상인 SKSE Menu Framework 가속을 "확인 필요"로 표시하던 것도 고쳤습니다.

**처음이라면** ZIP을 게임과 MO2 밖에 풀고 `설치 시작 - Start Setup.exe`를 실행하세요. 압축 파일을 통째로 MO2에 넣으면 설치되지 않습니다.

**Windows의 PC 보호** 창이 뜰 수 있습니다. 바이러스가 발견됐다는 뜻이 아닙니다. 유료 코드 서명이 없고 받은 사람이 아직 적은 새 파일이라, Windows가 잘 모르는 파일이라고 알려 주는 것입니다. 배포 페이지에서 받은 ZIP의 SHA-256이 그 페이지의 값과 같으면 **추가 정보**를 누른 뒤 **실행**을 누르세요. 값이 다르거나 백신이 위협 이름을 표시하며 막으면 실행하지 말고 알려 주세요.

## 설치

1. **준비합니다.** MO2에서 쓸 프로필을 복제하고 프로필별 저장을 켭니다. 이름이 같은 .ess와 .skse 세이브 쌍을 따로 복사해 둡니다. %LOCALAPPDATA%\SkyrimStartup에 FontCache와 D3DCache가 있으면 함께 복사합니다. 게임과 MO2, 관련 도구를 모두 닫습니다.
2. **MO2를 고릅니다.** **MO2 선택**을 누르거나 ModOrganizer.exe를 창에 끌어다 놓습니다. 프로필을 확인합니다. 인스턴스가 여러 개면 직접 고릅니다. 고르기만 해서는 파일이 바뀌지 않습니다.
3. **설치합니다.** **설치**를 누르면 바꿀 파일과 백업 위치가 먼저 나옵니다. 확인한 뒤 **설치**를 한 번 더 누릅니다.
4. **게임을 한 번 실행합니다.** MO2에서 **설치한 프로필**을 고르고 SKSE로 메인 메뉴까지 갑니다. 도우미는 MO2의 시작 프로필을 바꾸지 않습니다. 게임과 MO2를 닫고 도우미로 돌아오면 결과가 나옵니다.

| 이름 | 바꾸는 것 | 적용 범위 |
|---|---|---|
| 게임 가속 (SKSE 본체) | 모드 폴더 하나를 추가하고 프로필에서 켭니다. | 선택한 프로필 |
| MO2 가속 (공용 파일) | ModOrganizer.exe와 USVFS 파일 4개를 바꿉니다. | 이 MO2를 쓰는 **모든 게임과 프로필, 외부 도구** |

MO2 가속을 원하지 않으면 **MO2 가속도 설치**의 체크를 풉니다. 1.7.104에서는 USVFS만 바꾸는 구성을 권장합니다. MO2 실행 파일까지 바꾸면 메뉴가 늦게 뜰 수 있습니다. 이미 다섯 파일을 모두 바꿨다면 MO2 가속을 되돌린 뒤 USVFS만 다시 설치하세요.

이전판이 있으면 이 프로필에서 이전판을 끄고 새 모드를 켭니다. 확인된 이전판만 자동으로 바꿉니다. 설정을 고쳤거나 다른 파일이 섞인 이전판은 MO2의 Data 탭에서 ActiveStartupSuite.dll과 .ini를 확인하세요.

## 결과 읽기

제목이 결론이고 바로 아래가 할 일입니다. 그 아래 막대는 설치 상태입니다. 고른 항목을 모두 설치하면 가득 차고, 문제가 있으면 빨간색이 됩니다. 오른쪽 목록은 마지막 실행의 기록입니다. 문제가 있는 항목이 맨 위에 옵니다. 모든 프로필이 한 기록을 함께 쓰므로 시각을 확인하세요.

- **설치 전의 지원 모드 목록**은 이 프로필에서 찾은 모드입니다. 이 게임 버전에서 본체가 켜지 않는 모드는 뺍니다. 실제로 가속했는지는 게임을 한 번 실행한 뒤에 나옵니다.
- **공통 가속**은 파일 읽기, 문자열, 형 변환입니다. 모든 모드에 적용됩니다. RC 14에서 더한 없는 파일 확인, Steam 입력 시작, 주소 목록 메모리, 모드 메모리와 RC 16에서 더한 폴더 목록 읽기도 이번 실행에서 썼으면 이 줄의 수에 들어갑니다. RC 17에서 더한 Data 목록은 없는 파일 확인에 함께 셉니다. **자세히**를 누르면 이름이 나옵니다. 쓰지 않은 것은 **그 외 기능**에 이유와 함께 나오고, 할 일은 없습니다. FasterSaveAndStartupLoading, PluginFileMap, EnableParentIndex 가운데 하나를 켜 두면 파일 읽기, 문자열, 형 변환을 모두 그 모드에 맡깁니다. StreamCeilingFix 1.0.1과 1.0.2는 함께 켜도 셋 모두 가속합니다. 그 밖의 SKSE 플러그인이 게임의 파일 읽기를 먼저 바꿔 두면 파일 읽기만 그 플러그인에 맡깁니다. 두 플러그인이 같은 곳을 바꾸면 충돌할 수 있기 때문입니다. 이때 공통 가속은 2/3으로 나오고 문자열과 형 변환은 계속 가속합니다. 결과 화면에 그 플러그인의 이름이 나옵니다.
- **오른쪽 숫자**는 가속한 처리 수입니다. 줄어든 시간이 아닙니다.
- **걸린 시간**은 게임 가속이 로드된 뒤 메인 메뉴까지입니다. MO2가 뜨는 시간은 들어 있지 않습니다. PGLite를 업데이트한 뒤의 첫 실행은 PGLite가 캐시를 새로 만들기 때문에 훨씬 오래 걸릴 수 있습니다.
- **자세히**를 누르면 공통 가속, 모드 전용, 추가 연동, 문자 변환을 나눠 센 수와 모드별 문자 변환이 나옵니다. 문자 변환은 가속과 별도 기능입니다.
- **그 외 기능**은 이번 실행에서 가속하지 않은 기능입니다. 고장이라는 뜻이 아닙니다. 펼치면 기능마다 이유와 할 일이 나옵니다.

| 표시 | 뜻과 할 일 |
|---|---|
| 대상 없음 | 이번 실행에 처리할 작업이 없었습니다. 할 일은 없습니다. |
| 미적용 | 모드의 원래 방식으로 처리했습니다. 가속을 지원하지 않는 모드 버전이면 할 일이 없습니다. 다른 이유가 나오면 확인하세요. |
| 일부 적용 | 지원하는 작업만 가속했습니다. 여러 스레드가 겹쳐 나머지를 모드에 맡긴 경우도 이렇게 나옵니다. 모드는 정상 작동합니다. |
| 비교만 | 원본과 결과만 대조했습니다. 가속할 것이 하나뿐이면 첫 비교에 쓰여 이렇게 나옵니다. 오류가 아니며 가속한 수에 넣지 않습니다. 1.5.97의 원래 데이터를 쓰면 SKSE Menu Framework가 그럴 수 있습니다. |
| 모드 미감지, 확인 불가 | 실행 중 모드를 찾지 못했거나 기록이 부족합니다. |
| 확인 필요 | 기록이 불완전합니다. 시각을 확인하고 다시 실행하세요. |
| 오류 | 게임에서 저장하지 말고 기록과 로그를 보관하세요. |

**기록 보기**에서 자세한 내용을 보고 **복사**합니다. 확인할 항목이 있으면 이 버튼이 오른쪽 아래에 크게 나옵니다. 복사한 내용에는 경로와 프로필 이름이 없으므로 문제를 알릴 때 그대로 붙여 넣으면 됩니다. 원본 기록은 문서 폴더의 My Games\Skyrim Special Edition\SKSE\ActiveStartupSuite.log입니다. [기능별 설명](Docs/RC17.md)

## 되돌리기

게임과 MO2를 닫고 같은 도우미를 엽니다. 되돌릴 항목 옆의 **되돌리기**를 누르고 목록을 확인합니다. 둘 다 설치했다면 각각 되돌립니다.

- **게임 가속**은 선택한 프로필의 SkyrimStartupBoost-1240.restore 기록으로 되돌립니다. 설치할 때 바꾼 줄만 고치고, 꺼 두었던 이전판을 다시 켭니다. **다시 켜지는 이전판이 RC 14나 그보다 앞선 판이면, FasterSaveAndStartupLoading 2.1.0과 Modex를 함께 켰을 때 메뉴 전에 게임이 꺼질 수 있습니다.** 이때 둘 다 쓴다면 되돌린 뒤 FasterSaveAndStartupLoading을 끄세요. RC 15나 RC 16으로 돌아간다면 그대로 두어도 됩니다. 이전판까지 없애려면 그 판을 설치한 도우미로 한 번 더 되돌립니다. 이전판이 없어졌거나 바뀌었으면 켜지 않고 알려 줍니다. 다른 프로필이 쓰는 모드 폴더, 설치 전부터 있던 폴더, 직접 고친 폴더는 남겨 둡니다. 설치한 뒤 복제한 프로필에서는 그 프로필의 목록만 바꿉니다.
- **MO2 가속**은 MO2 옆 SkyrimStartupBoost.backup-v1의 원본으로 되돌립니다. RC 18의 MO2 가속은 도우미 15로 되돌리세요. 앞선 도우미는 새 `ModOrganizer.exe`를 지원하지 않는 파일로 보고 바꾸지 않습니다. RC 17까지의 파일이 아니라 설치 전의 원본으로 돌아갑니다. 아이콘을 바꾼 MO2에 설치했다면 RC 9 이상의 도우미로 되돌리세요. RC 8까지의 도우미는 이 백업을 손상된 것으로 봅니다. **설치한 뒤에** 아이콘을 바꿨다면 RC 10 이상의 도우미(도우미 7)가 필요합니다. 설치 전 USVFS가 0.5.7.2-pr99의 alpha.1부터 alpha.8까지였다면 RC 12 이상의 도우미(도우미 9)로 되돌리세요. RC 11까지의 도우미는 이 백업도 손상된 것으로 봅니다. 되돌린 뒤에도 그렇게 나오지만 파일은 원래대로 돌아와 있고, 그 도우미로 이전판을 되돌리는 것도 됩니다.
- 세이브와 캐시는 다루지 않습니다. 필요하면 복사해 둔 것으로 되돌리세요.

**백업이 없거나 손상됐다고 나오면** 게임을 실행하지 말고 백업 폴더를 그대로 두세요. 모드팩 배포자에게 같은 버전의 원본을 요청하세요. 본체나 공용 파일을 임의로 지우거나 다른 관리 도구와 섞어 쓰지 마세요.

이동을 강제로 반복하는 시험에서 설치하지 않은 상태와 설치한 상태 모두 충돌한 적이 있습니다. 원인과 장기 안정성은 확인 중이므로 누락 경고가 없는 세이브의 사본으로 시험하세요.

## 지원 범위

- Windows x64, .NET Framework 4.8, VC++ x64 14.50 이상
- Steam 1.5.97, 1.6.1170, 1.7.104와 각각 SKSE64 2.0.20, 2.2.8, 2.3.1 및 스크립트, 맞는 Address Library(1.7.104는 V5)
- 1.6.1170에서는 SKSE64 2.2.6도 됩니다. SKSE 파일과 스크립트는 모두 같은 버전이어야 합니다. RC 10까지의 도우미는 2.2.8만 받았습니다.
- MO2 가속은 MO2 2.5.2 공식판, 번들 USVFS 또는 0.5.7.2-pr99의 alpha.1부터 alpha.9까지, VC++ x86 14.44 이상
- 1.6.640, GOG, VR은 지원하지 않습니다. MO2 파일이 지원하는 원본과 다르면 바꾸지 않습니다. `ModOrganizer.exe`는 아이콘만 바뀐 것도 지원합니다. MO2를 낮은 버전으로 바꾸지 마세요.
- 모드별 가속은 게임 버전과 모드 버전에 따라 꺼질 수 있습니다. [게임 버전별 가속 표](https://github.com/servaltullius/Skyrim-Startup-Boost#게임-버전별-가속)에서 확인하세요.
- 1.6.1170에서 Wheeler 1.2나 ctd-fix 1.0.1을 쓰면 세이브를 불러올 때 로딩이 끝나지 않거나 게임이 꺼질 수 있습니다. Wheeler의 문제이고 Wheeler Refined 1.3.4에는 없습니다.
- 로컬 고정 디스크의 일반 폴더를 쓰세요. 연결 폴더와 일부 긴 경로는 자동 설치하지 않습니다.

도우미가 마지막으로 성공한 대상은 %LOCALAPPDATA%\SkyrimStartup\Setup-RC2.txt에 저장합니다. 직접 설치하려면 Manual의 -MO2.zip 하나만 MO2에 설치하세요. 이 방법은 게임 가속만 설치하며 되돌릴 때도 MO2에서 합니다. 공용 파일 라이선스는 Docs/NOTICE.md, 도우미 코드는 Docs/Manager에 있습니다.

## English

**RC 18 fixes a rare crash of MO2 while it starts the game.** When MO2 starts the game, several of its threads read and write the settings in `ModOrganizer.ini`. If two of them do it at the same moment, MO2 can read a wrong value or close, and if it closes the game does not start. Official MO2 2.5.2 has this problem, and the MO2 boost up to RC 17 had it too. Now only one thread at a time reads or writes the settings.

In a test that makes two threads collide all the time, the MO2 of RC 17 failed all 12 times. It read wrong values 11 times and closed once. The new MO2 passed the same test 42 times out of 42. We do not know how often MO2 closes in normal use.

Only one file changed, the `ModOrganizer.exe` of the MO2 boost. The core 1.2.4.0 and the USVFS files are those of RC 17, and nothing in this release makes the game start faster. **If you keep the original `ModOrganizer.exe`, the problem stays.** That is the case without the MO2 boost, and on 1.7.104 if you replace only USVFS as recommended.

You do not need FasterSaveAndStartupLoading next to Boost. If you keep it on, it does the file reads, strings and casts, and with 2.1.0 the boost for the cell lists of Modex mostly stays off. With StreamCeilingFix on as well, version 2.1.0 turns off its own file reads, so nothing speeds up the reading of plugin files. In that case, turn off FasterSaveAndStartupLoading. Next to StreamCeilingFix 1.0.1 or 1.0.2, Boost then speeds up the file reads too.

**On 1.5.97 or 1.6.1170 with many mods, use [CRDW](https://www.nexusmods.com/skyrimspecialedition/mods/186434) next to Boost.** The game checks every file in the Data folder when it starts, and CRDW shortens this. In a large 1.6.1170 modpack with 220,000 loose files it took 80.4 seconds until the menu could be used without CRDW and 58.8 seconds with it. We measured each once, on one PC with the core of RC 14. RC 16 and later also shorten the start without CRDW, so the difference is smaller now. In this modpack the start with CRDW was still usually faster. We did not compare on 1.5.97. With few loose files you save less time. Get CRDW SE for 1.5.97 and CRDW AE for 1.6.1170. CRDW does not work on 1.7.104.

After you install CRDW, write `ShowPopUp=b:false` and `Mode=s:ACCELERATE` in `CRDW.ini`. It then reads the folders again each time the game starts. By default it asks at each start, and **No** uses a saved list. If you do that after a change to your mods, the game can miss new files.

**Already on an earlier version?** Extract this ZIP to a new folder, open Setup 15, and choose your MO2 and profile. Keep the existing mod folder and backups.

- **Game boost.** The core of RC 17 stays in use. From RC 4 to RC 16, select **Install**. Setup turns off the earlier core and turns on the new one.
- **MO2 boost.** This depends on what you have now.
  - If yours includes `ModOrganizer.exe`, **Update the MO2 boost** is ticked by default. Select **Install**, and Setup replaces only this file. MO2 then shows its standard icon, so add your own icon to the new file again.
  - If you replaced only USVFS, the MO2 boost does not change. If you come from RC 17, you have nothing to do.
  - If you never installed it and come from RC 17, **Install the MO2 boost too** is not ticked. Tick it and select **Install** only if you want it. From RC 4 to RC 16 it is ticked by default, so clear it before installing if you do not want it.

You also get the following, depending on the version you come from.

- **From RC 16 or older.** With many plugins the game starts sooner. Many SKSE mods, and the game too, read every name in the Data folder at the start. The core reads this list ahead, once for the mods and once for the game, and shares it. We started the two versions in turns, six times each, in a large 1.6.1170 modpack with 7,393 names directly in Data, with CRDW and the MO2 boost. From the start of MO2 to a menu that answers, RC 16 took between 58.1 and 62.1 seconds (60.4 on average), and RC 17 took between 56.0 and 60.6 seconds (58.3 on average). This is one PC, and the same version also differs by about 4 seconds from start to start. Without such mods, or with few plugins, the difference is smaller. On 1.5.97 and 1.7.104 we only checked the results, in small test setups. [Details](Docs/RC17.md#english)
- **From RC 15 or older.** Without CRDW the game starts sooner. The game walks through eight folders below Data at the start and asks Windows for the size of every file. The core reads ahead and answers in its place. It also works on 1.7.104, where CRDW does not. In a large 1.6.1170 modpack with 220,000 loose files and without CRDW, the time to the menu fell from between 75.0 and 80.1 seconds to between 67.3 and 71.5 seconds. That is three starts each on one PC, and that MO2 also read files ahead, which the released one does not. If you already use CRDW, this change makes almost no difference. **Do not change mod files while the game starts.** If a file changes after the core read it, the game can see the earlier name or size.
- **From RC 14 or older.** The game no longer closes during the start. With RC 14, FasterSaveAndStartupLoading 2.1.0 and Modex together, it closed before the main menu. Now you can keep both mods on. The core also speeds up the reading of plugin files next to [StreamCeilingFix](https://github.com/nicktheduke/StreamCeilingFix) 1.0.1 or 1.0.2. If you use StreamCeilingFix because you have thousands of plugins, keep it on.
- **From RC 13 or older.** The game starts sooner. In a large 1.6.1170 modpack with 4,261 plugins, the time from the start of MO2 to a menu that answers fell from 66.8 seconds to between 58 and 60 seconds. This is one PC, and we could not keep every condition the same ([how we measured](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.3.13-rc.14/startup/suite/docs/RC14.md#english)). With fewer mods the difference is smaller. It shortens the checks for files that do not exist, the wait for the start of Steam Input, the time that some plugins need to read their Address Library list, and the time that PGLite and Floating Subtitles spend on memory. The last two work only for plugins that are installed through MO2. We have not tested with a gamepad connected. If the game does not find your gamepad, set Enabled to 0 under [SteamInput] in ActiveStartupSuite.ini and tell us.
- **From RC 12 or older.** The result screen gives better advice. On 1.5.97 and 1.6.1170, if Compass Navigation Overhaul 2.2.0 is in the Data folder of the game, its 6 second wait at startup stays. Setup gives the reason and tells you to install the mod through MO2. If two threads met in the boost for Modex, Wheeler or Photo Mode, it says **Partial** and not Error.
- **From RC 11 or older.** You also get these four.
  - Boosts for individual mods are on for 1.5.97 and 1.7.104. On 1.5.97 these are KID 4.1.0 and 5.0.1, Modex, Photo Mode, PGLite, CRDW, SKSE Menu Framework, Race Distribution Framework and the Wheeler icons. On 1.7.104 these are KID 4.1.0 and 5.0.1, Modex 3.0.2, Photo Mode 3.0.4 and the icons of Wheeler Refined 1.3.4. We compared every result with the original and found no difference. We have not checked a large modpack on these two game versions yet.
  - The core prepares the icons of Wheeler Refined 1.3.4. In a large 1.6.1170 modpack with 1,890 icons, the time that Wheeler takes at startup fell from 3.1 to 1.1 seconds. That is one launch each, and with few icons the difference is small.
  - Mods that are installed straight into the Data folder of the game are boosted as well. SKSE loads those first, so their boost could stay off. Compass Navigation Overhaul 2.2.0 is the exception. Install it through MO2 to remove its wait.
  - Setup accepts USVFS 0.5.7.2-pr99 from alpha.1 to alpha.9, and an MO2 where only the two DLLs come from one of them. Before, it accepted only alpha.9. Undo puts your own files back.
- **From RC 10 or older.** Setup accepts SKSE 2.2.6 on 1.6.1170. If the game version is the reason for a refusal, the screen shows the version you have and the ones that are supported. Unsupported versions such as 1.6.640 still cannot be installed.
- **From RC 9 or older.** On 1.5.97 the core prevents the crash that Open Animation Replacer causes when you quit, with 2.3.6, 3.0.2, 3.1.5, 3.1.6, 3.2.0 and 3.2.1. Up to RC 9 only 3.0.2 was covered. The crash happens without Boost too, and we checked the protection in small test setups. The name search and list sort of this mod are accelerated on 1.5.97 as well. You can put your own icon on the new `ModOrganizer.exe` after installing the MO2 boost, and the boost and Undo keep working. Copying your old `ModOrganizer.exe` over it removes the boost.
- **From RC 8 or older.** Setup accepts an `ModOrganizer.exe` whose only change is its icon, and another `skse64_loader.exe` of the right version. While the MO2 boost is installed MO2 shows its standard icon, and undoing it brings yours back.
- **From RC 7 or older.** On 1.7.104 the game no longer closes at startup when Compass Navigation Overhaul 2.2.0 is enabled. A working SKSE Menu Framework boost no longer shows as needing a check with some fonts.

If FasterSaveAndStartupLoading, PluginFileMap or EnableParentIndex is on, Boost leaves file reads, strings and casts to that mod. Next to StreamCeilingFix 1.0.1 or 1.0.2, Boost accelerates all three. If any other SKSE plugin has already replaced the game's file reads, Boost leaves only those to it, because two plugins that change the same place can conflict. The common boost then shows 2/3, and strings and casts stay accelerated. The result screen names that plugin.

**New install.** Extract Full outside MO2 and Skyrim and run **설치 시작 - Start Setup.exe**. Do not install the outer ZIP into MO2. Windows may show "Windows protected your PC" because the program has no paid code signature and few people have downloaded it yet. It does not mean a virus was found. If the ZIP matches the checksum on the release page, choose **More info** and then **Run anyway**. If it differs or your antivirus names a threat, do not run it.

1. Clone your profile in MO2 with local saves. Back up matching .ess and .skse files, and FontCache / D3DCache in %LOCALAPPDATA%\SkyrimStartup if present. Close the game, MO2 and other tools.
2. Select **English** at the top right. Choose or drop ModOrganizer.exe, then check the profile. This changes nothing yet.
3. **Install** first lists every file it will change and where the backups go. Select **Install** again to go ahead.
4. In MO2 choose this profile and launch SKSE to the main menu. Close both and return to Setup to see the result.

**Game boost** is the SKSE core and applies to the selected profile only. **MO2 boost** replaces ModOrganizer.exe and four USVFS files, called Shared files in earlier versions. It applies to **every game, profile and external tool** that uses this MO2. Clear **Install the MO2 boost too** to skip it. On 1.7.104 the recommended choice replaces only USVFS, because a replaced ModOrganizer.exe can delay the menu.

The headline is the verdict and the line below it says what to do. The bar is full when everything you chose is installed and turns red on a problem. The list on the right is the last launch. All profiles share that record, so check the time. A mod version without acceleration is listed as Not applied. It works as usual and needs no action. The first launch after a PGLite update can take much longer, because PGLite rebuilds its cache. Numbers count accelerated calls, not time saved. The time shown runs from the game boost loading to the main menu. The common boost row also counts the features from RC 14 and RC 16 that this launch used. The Data list from RC 17 counts as missing file checks. **Details** names them and splits the total into common, dedicated, added and text conversion, and adds the text conversion count to each mod. **N other features** lists what this launch did not accelerate, with a reason and a next step for each. It does not mean something broke. **No work** needs no action. **Not applied** means the mod kept its original behavior, with the reason next to it. **Partial** means that Boost did some of the work and left the rest to the mod. On **Error**, stop saving and keep the logs. **Show record** has the full record, and **Copy** leaves out paths and the profile name.

**Undo** sits next to each installed part. Undo both if you installed both. Undo the MO2 boost of RC 18 with Setup 15. Earlier ones do not know the new `ModOrganizer.exe` and leave it alone. The undo brings back your original files, not those of RC 17. Undoing the game boost turns the previous version on again. If that version is gone or has changed, Setup leaves it off and tells you. **If the version that comes back is RC 14 or older, the game can close before the menu with FasterSaveAndStartupLoading 2.1.0 and Modex both on.** In that case, turn off FasterSaveAndStartupLoading after the undo if you use both. RC 15 and RC 16 do not need this. If your MO2 had its own icon, undo the MO2 boost with Setup 6 or later, because earlier ones report that backup as damaged. If you changed the icon **after** the install, you need Setup 7 or later. If your MO2 had USVFS 0.5.7.2-pr99 from alpha.1 to alpha.8, you need Setup 9 or later, because earlier ones report that backup as damaged too. They still do so after the undo, but your files are back and those versions can undo their own game boost. Undoing the game boost turns the earlier version back on. To remove that one as well, undo it with the Setup that installed it. Setup never touches saves or caches. If a backup is reported missing or damaged, do not start the game, keep the folder and ask your pack maintainer for the same original files. Forced repeated travel has crashed both with and without Boost, so test on a copy of a save with no missing masters.

Requires Windows x64, .NET Framework 4.8, VC++ x64 14.50+, and Steam 1.5.97 / 1.6.1170 / 1.7.104 with SKSE 2.0.20 / 2.2.8 / 2.3.1, matching scripts and Address Library (V5 for 1.7.104). SKSE 2.2.6 works on 1.6.1170 too. The SKSE files and scripts all have to be the same version. Setup accepted only 2.2.8 up to RC 10. The MO2 boost needs official MO2 2.5.2 with its bundled USVFS or 0.5.7.2-pr99 from alpha.1 to alpha.9, and VC++ x86 14.44+. A `ModOrganizer.exe` with only its icon changed is supported too. Do not downgrade MO2. On 1.6.1170, Wheeler 1.2 and ctd-fix 1.0.1 can hang or close the game when you load a save. That is a flaw in Wheeler, and Wheeler Refined 1.3.4 does not have it. For a manual install of the game boost only, use the single -MO2.zip in Manual. [Core guide](Docs/RC17.md) Boosts for individual mods depend on the game and mod version. See the [support table](https://github.com/servaltullius/Skyrim-Startup-Boost#게임-버전별-가속).
