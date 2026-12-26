# Skyrim Startup Boost · Full 1.2.3.12 RC 13 · 도우미 10

**RC 12를 잘 쓰고 있다면** 바꾸지 않아도 됩니다. 가속하는 모드는 같고, 대형 모드팩에서 잰 시작 시간도 비슷했습니다. RC 13은 결과 화면의 안내를 고친 판입니다. 1.5.97과 1.6.1170에서 Compass Navigation Overhaul 2.2.0을 게임의 Data 폴더에 두면 시작할 때의 6초 대기가 남습니다. 이제 도우미가 그 이유를 알려 주고 MO2에 설치하라고 안내합니다. RC 12의 도우미는 할 일이 없다고 했습니다. Modex, Wheeler, Photo Mode에서 여러 스레드가 겹쳐 일부만 가속했을 때는 오류로 표시했는데, 이제 **일부 적용**으로 표시합니다. 이 경우는 코드에서 찾았고 게임에서 나온 적은 없습니다.

**RC 11이나 그 전 판을 1.5.97이나 1.7.104에서 쓰고 있다면** 이 판으로 바꾸는 편이 좋습니다. 시험하지 않아 꺼 두었던 모드별 가속을 RC 12부터 켰습니다. 1.5.97에서는 KID 4.1.0과 5.0.1, Modex, Photo Mode, PGLite, CRDW, SKSE Menu Framework, Race Distribution Framework, Wheeler의 아이콘입니다. 1.7.104에서는 KID 4.1.0과 5.0.1, Modex 3.0.2, Photo Mode 3.0.4, Wheeler Refined 1.3.4의 아이콘입니다. 게임에서 원본과 결과를 모두 대조했고 차이는 없었습니다. 작은 시험 구성에서 확인했으며, 이 두 버전의 대형 모드팩에서는 아직 확인하지 못했습니다.

**Wheeler Refined 1.3.4를 쓰는데 RC 11이나 그 전 판이라면** 이 판으로 바꾸는 편이 좋습니다. RC 12부터 이 모드의 아이콘도 미리 만들어 시작 시간을 줄입니다. 세 게임 버전에서 작동합니다. 아이콘이 1,890개인 1.6.1170 대형 모드팩에서 Wheeler가 시작할 때 쓰는 시간이 3.1초에서 1.1초로 줄었습니다. 메뉴까지 걸린 전체 시간은 66.0초와 65.5초로 거의 같았습니다. 한 번씩 잰 값이고, 아이콘이 적으면 차이가 작습니다.

**USVFS 때문에 MO2 가속을 설치하지 못했다면 다시 해 보세요.** RC 11까지의 도우미는 USVFS 0.5.7.2-pr99 가운데 alpha.9만 받았습니다. 이제 alpha.1부터 alpha.9까지 받고, DLL 두 개만 그 판으로 바꾼 MO2에도 설치합니다. 되돌리면 쓰던 파일이 그대로 돌아옵니다.

**가속할 모드를 MO2가 아니라 게임의 Data 폴더에 직접 설치했는데 RC 11이나 그 전 판이라면** 이 판으로 바꾸는 편이 좋습니다. SKSE는 그 폴더의 모드를 먼저 부르므로 KID, Modex, PGLite 같은 모드의 가속이 빠질 수 있었습니다. RC 12부터 이런 배치에서도 가속합니다. Compass Navigation Overhaul 2.2.0은 예외입니다. 이 모드는 로드되면서 6초를 기다리므로 게임 폴더에 두면 본체보다 먼저 기다립니다. MO2에 설치하면 이 대기가 없어집니다.

**1.6.1170에서 모드를 MO2로 설치했고, RC 10이나 RC 11을 잘 쓰고 있고, Refined 1.3.4를 쓰지 않는다면** 바꾸지 않아도 됩니다. 이 게임 버전의 다른 가속과 MO2 가속의 파일은 같습니다.

**RC 10까지의 도우미가 설치를 막았다면** 이 판으로 다시 해 보세요. 1.6.1170에서 SKSE 2.2.6을 써도 설치할 수 있습니다. 게임 버전 때문에 막히면 화면에 지금 버전과 지원하는 버전이 나옵니다. 1.6.640처럼 지원하지 않는 버전에는 이 판으로도 설치할 수 없습니다.

**RC 8이나 RC 9를 설치해 잘 쓰고 있다면** 1.6.1170에서는 Refined 1.3.4를 쓸 때만 바꾸면 됩니다. 1.5.97에서 Open Animation Replacer를 쓴다면 RC 10에서 더한 것도 함께 적용됩니다. 이 모드의 이름 검색과 목록 정렬 가속이 1.5.97에서도 켜집니다. 애니메이션 파일 약 3만 7천 개로 쟀을 때 0.7초쯤 줄었습니다. 이 게임 버전에서 Open Animation Replacer 때문에 게임을 끌 때 나던 충돌도 막습니다. Boost가 없어도 나던 충돌이며, RC 9까지는 3.0.2에서만 막았습니다. 막히는 것은 작은 시험 구성에서 확인했고, 1.5.97 대형 모드팩에서는 아직 확인하지 못했습니다. 1.6.1170과 1.7.104에는 이 기능이 없습니다.

**RC 4부터 RC 12까지를 이미 설치했다면** 이 ZIP을 새 폴더에 풀고 도우미에서 **설치**를 누르세요. 이전 게임 가속을 끄고 새 모드를 켭니다. MO2 가속을 이미 적용했다면 그대로 둡니다. 적용하지 않았다면 **MO2 가속** 칸이 기본으로 선택되어 있으니, 원하지 않으면 설치 전에 체크를 푸세요. 기존 모드 폴더와 백업은 지우지 마세요.

**RC 10에서는 1.5.97의 가속을 하나 더하고, 게임을 끌 때의 충돌을 막고, 도우미를 고쳤습니다.** 1.5.97에서도 Open Animation Replacer의 애니메이션 이름 검색과 목록 정렬을 가속합니다. 1.5.97에서 이 모드 때문에 끌 때 나던 충돌은 2.3.6, 3.0.2, 3.1.5, 3.1.6, 3.2.0, 3.2.1에서 막습니다. 도우미는 설치하기 전 화면에서 확인한 것과 직접 할 일을 나눠 보여 줍니다. 자기가 바꾸는 파일만 백업하고, 세이브와 캐시는 백업하지 않는다고 분명히 적었습니다. MO2 가속을 설치한 뒤 새 `ModOrganizer.exe`의 아이콘을 바꿔도 가속과 되돌리기가 그대로 됩니다. RC 9까지는 지원하지 않는 파일로 보고 되돌리기도 막았습니다. 예전 `ModOrganizer.exe`를 덮어쓰면 MO2 가속이 풀리니, 아이콘은 새 파일에 넣으세요. 1.7.104의 권장 구성처럼 MO2를 원본으로 둔 경우에도 아이콘을 바꾸면 오류로 나오던 것을 고쳤습니다. 지원 모드 목록에서는 1.5.97과 1.7.104에서 본체가 켜지 않는 모드를 뺐습니다. MO2에서 프로필을 복제하고 돌아오면 새 프로필이 바로 목록에 나옵니다.

**RC 9에서 고친 것은 도우미의 설치 검사입니다.** 모드팩 중에는 `ModOrganizer.exe`의 아이콘을 바꾸거나 공식 파일과 다른 `skse64_loader.exe`를 넣은 것이 있습니다. RC 8은 이런 파일을 지원하지 않는 파일로 보고 설치를 막았습니다. 이제는 아이콘만 바뀐 MO2와 버전이 맞는 로더로도 설치할 수 있습니다. MO2 가속을 설치하면 MO2 아이콘이 기본 모양으로 바뀌고, 되돌리면 원래 아이콘으로 돌아옵니다. SKSE 파일이 없을 때와 다를 때의 안내도 나눴습니다.

**RC 8에서 고친 것은 두 가지입니다.** 1.7.104에서 Compass Navigation Overhaul 2.2.0을 켜 두면 게임이 꺼지던 문제를 고쳤으니, 1.7.104를 쓰면 바꾸는 편이 좋습니다. 일부 글꼴 구성에서 SKSE Menu Framework 가속이 정상인데도 "확인 필요"로 나오던 것도 고쳤습니다. 1.5.97과 1.6.1170에서 문제없이 쓰고 있었다면 급하지 않습니다.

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
- **공통 가속**은 파일 읽기, 문자열, 형 변환입니다. 모든 모드에 적용됩니다. 다른 SKSE 플러그인이 게임의 파일 읽기를 먼저 바꿔 두면 공통 가속 가운데 파일 읽기만 그 플러그인에 맡깁니다. 두 플러그인이 같은 곳을 바꾸면 충돌할 수 있기 때문입니다. 이때 공통 가속은 2/3으로 나오고 문자열과 형 변환은 계속 가속합니다. 결과 화면에 그 플러그인의 이름이 나옵니다.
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

**기록 보기**에서 자세한 내용을 보고 **복사**합니다. 확인할 항목이 있으면 이 버튼이 오른쪽 아래에 크게 나옵니다. 복사한 내용에는 경로와 프로필 이름이 없으므로 문제를 알릴 때 그대로 붙여 넣으면 됩니다. 원본 기록은 문서 폴더의 My Games\Skyrim Special Edition\SKSE\ActiveStartupSuite.log입니다. [기능별 설명](Docs/RC13.md)

## 되돌리기

게임과 MO2를 닫고 같은 도우미를 엽니다. 되돌릴 항목 옆의 **되돌리기**를 누르고 목록을 확인합니다. 둘 다 설치했다면 각각 되돌립니다.

- **게임 가속**은 선택한 프로필의 SkyrimStartupBoost-12312.restore 기록으로 되돌립니다. 설치할 때 바꾼 줄만 고치고, 꺼 두었던 이전판을 다시 켭니다. 이전판까지 없애려면 그 판을 설치한 도우미로 한 번 더 되돌립니다. 이전판이 없어졌거나 바뀌었으면 켜지 않고 알려 줍니다. 다른 프로필이 쓰는 모드 폴더, 설치 전부터 있던 폴더, 직접 고친 폴더는 남겨 둡니다. 설치한 뒤 복제한 프로필에서는 그 프로필의 목록만 바꿉니다.
- **MO2 가속**은 MO2 옆 SkyrimStartupBoost.backup-v1의 원본으로 되돌립니다. 아이콘을 바꾼 MO2에 설치했다면 RC 9 이상의 도우미로 되돌리세요. RC 8까지의 도우미는 이 백업을 손상된 것으로 봅니다. **설치한 뒤에** 아이콘을 바꿨다면 RC 10 이상의 도우미(도우미 7)가 필요합니다. 설치 전 USVFS가 0.5.7.2-pr99의 alpha.1부터 alpha.8까지였다면 RC 12 이상의 도우미(도우미 9)로 되돌리세요. RC 11까지의 도우미는 이 백업도 손상된 것으로 봅니다. 되돌린 뒤에도 그렇게 나오지만 파일은 원래대로 돌아와 있고, 그 도우미로 이전판을 되돌리는 것도 됩니다.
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

**Already on RC 12 and it works?** You can keep it. RC 13 boosts the same mods, and startup in a large modpack took about the same time. It corrects what the result screen says. On 1.5.97 and 1.6.1170, if Compass Navigation Overhaul 2.2.0 is in the Data folder of the game, its 6 second wait at startup stays. Setup now gives the reason and tells you to install the mod through MO2. The RC 12 helper said that there was nothing to do. If two threads met in the boost for Modex, Wheeler or Photo Mode, the helper called it an error. It now says **Partial**. We found that in the code and have not seen it in a game.

**Do you play on 1.5.97 or 1.7.104 with RC 11 or older?** Then update. RC 12 turned on boosts for individual mods that were off there because they had not been tested. On 1.5.97 these are KID 4.1.0 and 5.0.1, Modex, Photo Mode, PGLite, CRDW, SKSE Menu Framework, Race Distribution Framework and the Wheeler icons. On 1.7.104 these are KID 4.1.0 and 5.0.1, Modex 3.0.2, Photo Mode 3.0.4 and the icons of Wheeler Refined 1.3.4. In game we compared every result with the original and found no difference. That was in small test setups. We have not checked a large modpack on these two game versions yet.

**Do you use Wheeler Refined 1.3.4 with RC 11 or older?** Then update. Since RC 12 the core prepares the icons of this mod as well, on all three game versions. In a large 1.6.1170 modpack with 1,890 icons, the time that Wheeler takes at startup fell from 3.1 to 1.1 seconds. The time to the main menu was almost the same, 66.0 and 65.5 seconds. That is one launch each, and with few icons the difference is small.

**Could you not install the MO2 boost because of USVFS?** Then try again. Of USVFS 0.5.7.2-pr99, Setup accepted only alpha.9 up to RC 11. It now accepts alpha.1 to alpha.9, and an MO2 where only the two DLLs come from one of them. Undo puts your own files back.

**Are supported mods installed straight into the Data folder of the game, not through MO2, and do you use RC 11 or older?** Then update. SKSE loads those first, so the boost for mods like KID, Modex and PGLite could stay off. Since RC 12 they are boosted there as well. Compass Navigation Overhaul 2.2.0 is the exception. It waits 6 seconds while it loads, and in the game folder that happens before Boost loads. Install it through MO2 to remove the wait.

**Already on RC 10 or RC 11 on 1.6.1170, with your mods in MO2 and without Refined 1.3.4?** You can keep it if it works. The other boosts on this game version and the files of the MO2 boost are the same.

**The result screen explains a common boost of 2/3.** If another SKSE plugin has already replaced the game's file reads, Boost leaves those to it, because two plugins that change the same place can conflict. The common boost then shows 2/3, and strings and casts stay accelerated. The result screen names that plugin. Up to RC 11 it only said that the record was incomplete.

**Did Setup refuse to install up to RC 10?** Try again with this one. It accepts SKSE 2.2.6 on 1.6.1170. If the game version is the reason, the screen now shows the version you have and the ones that are supported. Unsupported versions such as 1.6.640 still cannot be installed.

**Already on RC 8 or RC 9 and it works?** On 1.6.1170 you can keep it if you do not use Refined 1.3.4. On 1.5.97 with Open Animation Replacer you also get what RC 10 added. Its name search and list sort are accelerated there too, which saved about 0.7 seconds with 37,000 animation files. RC 10 also prevents the crash that this mod causes on 1.5.97 when you quit. It happens without Boost too, and up to RC 9 only 3.0.2 was covered. We checked this in small test setups, not yet in a large 1.5.97 modpack. The other two game versions have no exit protection.

**Already on RC 4 to RC 12?** Extract this ZIP to a new folder, open Setup 10 and select **Install**. It turns off the earlier game boost and turns on the new one. An MO2 boost that is already installed stays as it is. If you never installed it, the **MO2 boost** box is ticked by default. Clear it before installing if you do not want it. Keep the existing mod folder and backups.

**New in RC 10.** On 1.5.97 the animation name search and list sort of Open Animation Replacer are accelerated too, and the crash on exit is prevented with 2.3.6, 3.0.2, 3.1.5, 3.1.6, 3.2.0 and 3.2.1. The screen before an install separates what Setup has checked from what is left to you. It also says that Setup backs up only the files it changes, not your saves or caches. You can now put your own icon on the new `ModOrganizer.exe` after installing the MO2 boost, and the boost and Undo keep working. Up to RC 9, Setup called that file unsupported and blocked Undo. Copying your old `ModOrganizer.exe` over it still removes the boost. The same goes for an MO2 that Setup left as it was, which is the recommended choice on 1.7.104. On 1.5.97 and 1.7.104 the list of supported mods leaves out mods that the core never accelerates there. A profile you copy in MO2 shows up as soon as you come back to Setup.

**Fixed in RC 9.** Some modpacks put their own icon on `ModOrganizer.exe` or ship another `skse64_loader.exe`. Setup 5 treated those files as unsupported and refused to install. Setup 6 and later accept an MO2 whose only change is its icon and a loader of the right version. While the MO2 boost is installed MO2 shows its standard icon, and undoing it brings yours back. A missing SKSE file and a different one now get their own message.

**Fixed in RC 8.** On 1.7.104 the game no longer closes at startup when Compass Navigation Overhaul 2.2.0 is enabled, so update if you play on 1.7.104. Some font setups showed a working SKSE Menu Framework boost as needing a check. That is fixed too. On 1.5.97 and 1.6.1170 there is no hurry if everything works.

**New install.** Extract Full outside MO2 and Skyrim and run **설치 시작 - Start Setup.exe**. Do not install the outer ZIP into MO2. Windows may show "Windows protected your PC" because the program has no paid code signature and few people have downloaded it yet. It does not mean a virus was found. If the ZIP matches the checksum on the release page, choose **More info** and then **Run anyway**. If it differs or your antivirus names a threat, do not run it.

1. Clone your profile in MO2 with local saves. Back up matching .ess and .skse files, and FontCache / D3DCache in %LOCALAPPDATA%\SkyrimStartup if present. Close the game, MO2 and other tools.
2. Select **English** at the top right. Choose or drop ModOrganizer.exe, then check the profile. This changes nothing yet.
3. **Install** first lists every file it will change and where the backups go. Select **Install** again to go ahead.
4. In MO2 choose this profile and launch SKSE to the main menu. Close both and return to Setup to see the result.

**Game boost** is the SKSE core and applies to the selected profile only. **MO2 boost** replaces ModOrganizer.exe and four USVFS files, called Shared files in earlier versions. It applies to **every game, profile and external tool** that uses this MO2. Clear **Install the MO2 boost too** to skip it. On 1.7.104 the recommended choice replaces only USVFS, because a replaced ModOrganizer.exe can delay the menu.

The headline is the verdict and the line below it says what to do. The bar is full when everything you chose is installed and turns red on a problem. The list on the right is the last launch. All profiles share that record, so check the time. A mod version without acceleration is listed as Not applied. It works as usual and needs no action. The first launch after a PGLite update can take much longer, because PGLite rebuilds its cache. Numbers count accelerated calls, not time saved. The time shown runs from the game boost loading to the main menu. **Details** splits the total into common, dedicated, added and text conversion, and adds the text conversion count to each mod. **N other features** lists what this launch did not accelerate, with a reason and a next step for each. It does not mean something broke. **No work** needs no action. **Not applied** means the mod kept its original behavior, with the reason next to it. **Partial** means that Boost did some of the work and left the rest to the mod. On **Error**, stop saving and keep the logs. **Show record** has the full record, and **Copy** leaves out paths and the profile name.

**Undo** sits next to each installed part. Undo both if you installed both. If your MO2 had its own icon, undo the MO2 boost with Setup 6 or later, because earlier ones report that backup as damaged. If you changed the icon **after** the install, you need Setup 7 or later. If your MO2 had USVFS 0.5.7.2-pr99 from alpha.1 to alpha.8, you need Setup 9 or later, because earlier ones report that backup as damaged too. They still do so after the undo, but your files are back and those versions can undo their own game boost. Undoing the game boost turns the earlier version back on. To remove that one as well, undo it with the Setup that installed it. Setup never touches saves or caches. If a backup is reported missing or damaged, do not start the game, keep the folder and ask your pack maintainer for the same original files. Forced repeated travel has crashed both with and without Boost, so test on a copy of a save with no missing masters.

Requires Windows x64, .NET Framework 4.8, VC++ x64 14.50+, and Steam 1.5.97 / 1.6.1170 / 1.7.104 with SKSE 2.0.20 / 2.2.8 / 2.3.1, matching scripts and Address Library (V5 for 1.7.104). SKSE 2.2.6 works on 1.6.1170 too. The SKSE files and scripts all have to be the same version. Setup accepted only 2.2.8 up to RC 10. The MO2 boost needs official MO2 2.5.2 with its bundled USVFS or 0.5.7.2-pr99 from alpha.1 to alpha.9, and VC++ x86 14.44+. A `ModOrganizer.exe` with only its icon changed is supported too. Do not downgrade MO2. On 1.6.1170, Wheeler 1.2 and ctd-fix 1.0.1 can hang or close the game when you load a save. That is a flaw in Wheeler, and Wheeler Refined 1.3.4 does not have it. For a manual install of the game boost only, use the single -MO2.zip in Manual. [Core guide](Docs/RC13.md) Boosts for individual mods depend on the game and mod version. See the [support table](https://github.com/servaltullius/Skyrim-Startup-Boost#게임-버전별-가속).
