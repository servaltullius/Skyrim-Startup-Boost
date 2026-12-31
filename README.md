# Skyrim Startup Boost – SKSE

## 1.2.4.0 RC 18 · Full 베타

Steam Windows x64 1.5.97 / 1.6.1170 / 1.7.104용입니다. [필수 파일과 버전 조합](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/options/Full.md)을 먼저 확인하세요.

**[RC 18 Full ZIP 다운로드](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/download/v1.2.4.0-rc.18/Boost-Full-1.2.4.0-rc.18.zip)** · [체크섬](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/download/v1.2.4.0-rc.18/SHA256.txt) · [도우미 화면](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/verification/suitePhase3/rc18-setup/README.md) · [릴리스와 소스](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.4.0-rc.18)

**RC 18은 MO2가 게임을 띄우는 중에 드물게 꺼지던 문제를 고칩니다.** MO2는 게임을 띄울 때 `ModOrganizer.ini`의 설정을 여러 스레드에서 함께 읽고 씁니다. 두 스레드가 겹치면 틀린 값을 읽거나 MO2가 꺼지고, MO2가 꺼지면 게임도 시작되지 않습니다. 공식 MO2 2.5.2에 있는 문제이고, RC 17까지의 MO2 가속에도 남아 있었습니다. 이제 한 번에 한 스레드만 설정을 읽고 씁니다.

두 스레드가 계속 겹치게 만든 시험에서 RC 17의 MO2는 12번 모두 실패했습니다. 11번은 틀린 값을 읽었고 한 번은 꺼졌습니다. 새 MO2는 같은 시험을 42번 모두 통과했습니다. 평소에 얼마나 자주 꺼지는지는 재지 못했습니다.

바뀐 파일은 MO2 가속의 `ModOrganizer.exe` 하나입니다. 본체 1.2.4.0과 USVFS 파일은 RC 17과 같고, 게임이 켜지는 시간을 줄이는 변경은 없습니다. **원본 `ModOrganizer.exe`를 그대로 쓰면 이 문제도 남습니다.** MO2 가속을 설치하지 않았거나, 1.7.104에서 권장하는 대로 USVFS만 바꾼 경우입니다.

FasterSaveAndStartupLoading을 따로 켜 둘 필요는 없습니다. 켜 두면 파일 읽기, 문자열, 형 변환은 그 모드가 맡고, 2.1.0에서는 Modex의 셀 목록 가속도 대부분 쉽니다. StreamCeilingFix까지 셋을 모두 켜면 2.1.0이 파일 읽기를 스스로 쉬어서, 플러그인 파일 읽기를 아무도 가속하지 않습니다. 이때는 FasterSaveAndStartupLoading을 끄세요. StreamCeilingFix가 1.0.1이나 1.0.2면 본체가 파일 읽기까지 가속합니다. [자세한 설명](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/docs/RC17.md)

**이전 판을 쓰고 있었다면** 새 도우미에서 기존 MO2와 프로필을 선택하세요.

- **게임 가속.** RC 17의 본체는 그대로 씁니다. RC 4부터 RC 16까지는 **설치**를 누르면 이전 본체를 끄고 새 본체를 켭니다.
- **MO2 가속.** 지금 상태에 따라 다릅니다.
  - `ModOrganizer.exe`까지 바꿔 두었다면 **MO2 가속을 새 판으로 바꾸기**가 기본으로 선택되어 있습니다. **설치**를 누르면 이 파일 하나만 새 판으로 바꿉니다. 아이콘을 바꿔 두었다면 기본 모양이 되니 새 파일에 다시 넣으세요.
  - USVFS만 바꿔 두었다면 MO2 가속은 바뀌지 않습니다. RC 17에서 왔다면 할 일이 없습니다.
  - 적용하지 않았고 RC 17에서 왔다면 **MO2 가속도 설치**가 꺼져 있습니다. 원할 때만 체크하고 **설치**를 누르세요. RC 4부터 RC 16까지는 기본으로 선택되어 있으니, 원하지 않으면 설치 전에 체크를 푸세요.

쓰던 판에 따라 아래의 것도 함께 바뀝니다.

- **RC 16까지 쓰고 있었다면** 플러그인이 많을 때 게임이 더 빨리 켜집니다. 여러 SKSE 모드와 게임은 시작할 때 Data 폴더에 있는 이름을 처음부터 끝까지 읽습니다. 본체가 이 목록을 모드용과 게임용으로 한 번씩 미리 읽어 두고 나눠 줍니다. Data 바로 아래에 이름이 7,393개 있는 1.6.1170 대형 모드팩에서 CRDW와 MO2 가속을 모두 쓰고, 두 판을 번갈아 여섯 번씩 켰습니다. MO2를 켠 뒤 메뉴를 조작할 수 있을 때까지 RC 16은 58.1~62.1초(평균 60.4초), RC 17은 56.0~60.6초(평균 58.3초)였습니다. PC 한 대의 값이고, 같은 판도 켤 때마다 4초쯤 다릅니다. 이런 모드가 없거나 플러그인이 적으면 차이도 작습니다. 1.5.97과 1.7.104는 작은 시험 구성에서 결과만 확인했습니다. [자세한 설명](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/docs/RC17.md)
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

1. 새 설치 전에는 프로필을 복제하고 세이브 쌍과 캐시를 백업하세요. 게임과 MO2를 닫고 두 폴더 밖에 압축을 풉니다. Full ZIP을 MO2로 설치하거나 Manual의 본체를 중복 설치하지 마세요. 서명되지 않은 실행 파일이므로 배포처와 ZIP의 SHA-256을 대조하세요.
2. **설치 시작 - Start Setup.exe**에서 MO2와 복제한 프로필을 선택하고 **설치**를 누릅니다. 바꿀 파일과 백업 위치를 확인한 뒤 한 번 더 누릅니다.
3. 이 프로필에서 SKSE로 메뉴까지 진입한 뒤 게임과 MO2를 닫고 도우미로 돌아오면 가속한 모드가 나옵니다. 공용 기록이므로 시각을 확인하세요. [시험한 것과 한계](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/verification/suitePhase3/RESULTS.md#rc-18-full-도우미-15)

**MO2 가속**(이전 이름은 공용 옵션)은 같은 MO2의 모든 게임과 프로필에 영향을 줍니다. 원치 않으면 체크를 풀고 게임 가속만 설치하세요. 1.7.104에서는 MO2 원본을 유지하고 USVFS만 바꾸는 구성이 기본값입니다.

Steam Full beta. **RC 18 fixes a rare crash of MO2 while it starts the game.** When MO2 starts the game, several of its threads read and write the settings in `ModOrganizer.ini`. If two of them do it at the same moment, MO2 can read a wrong value or close, and if it closes the game does not start. Official MO2 2.5.2 has this problem, and the MO2 boost up to RC 17 had it too. Now only one thread at a time reads or writes the settings.

In a test that makes two threads collide all the time, the MO2 of RC 17 failed all 12 times. It read wrong values 11 times and closed once. The new MO2 passed the same test 42 times out of 42. We do not know how often MO2 closes in normal use.

Only one file changed, the `ModOrganizer.exe` of the MO2 boost. The core 1.2.4.0 and the USVFS files are those of RC 17, and nothing in this release makes the game start faster. **If you keep the original `ModOrganizer.exe`, the problem stays.** That is the case without the MO2 boost, and on 1.7.104 if you replace only USVFS as recommended.

You do not need FasterSaveAndStartupLoading next to Boost. If you keep it on, it does the file reads, strings and casts, and with 2.1.0 the boost for the cell lists of Modex mostly stays off. With StreamCeilingFix on as well, version 2.1.0 turns off its own file reads, so nothing speeds up the reading of plugin files. In that case, turn off FasterSaveAndStartupLoading. Next to StreamCeilingFix 1.0.1 or 1.0.2, Boost then speeds up the file reads too.

If you use an earlier version, open the new helper and choose your MO2 and profile.

- **Game boost.** The core of RC 17 stays in use. From RC 4 to RC 16, select **Install**. Setup turns off the earlier core and turns on the new one.
- **MO2 boost.** This depends on what you have now.
  - If yours includes `ModOrganizer.exe`, **Update the MO2 boost** is ticked by default. Select **Install**, and Setup replaces only this file. MO2 then shows its standard icon, so add your own icon to the new file again.
  - If you replaced only USVFS, the MO2 boost does not change. If you come from RC 17, you have nothing to do.
  - If you never installed it and come from RC 17, **Install the MO2 boost too** is not ticked. Tick it and select **Install** only if you want it. From RC 4 to RC 16 it is ticked by default, so clear it before installing if you do not want it.

You also get the following, depending on the version you come from.

- **From RC 16 or older.** With many plugins the game starts sooner. Many SKSE mods, and the game too, read every name in the Data folder at the start. The core reads this list ahead, once for the mods and once for the game, and shares it. We started the two versions in turns, six times each, in a large 1.6.1170 modpack with 7,393 names directly in Data, with CRDW and the MO2 boost. From the start of MO2 to a menu that answers, RC 16 took between 58.1 and 62.1 seconds (60.4 on average), and RC 17 took between 56.0 and 60.6 seconds (58.3 on average). This is one PC, and the same version also differs by about 4 seconds from start to start. Without such mods, or with few plugins, the difference is smaller. On 1.5.97 and 1.7.104 we only checked the results, in small test setups. [Details](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/docs/RC17.md#english)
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

Back up first and choose a cloned profile. The MO2 boost affects all games and profiles using this MO2. [Installation and recovery](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/options/Full.md#english) · [Core compatibility](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/docs/RC17.md#english)

### Windows 경고가 뜨는 이유

도우미를 처음 열면 **Windows의 PC 보호** 창이 뜰 수 있습니다. 바이러스가 발견됐다는 뜻이 아닙니다. 유료 코드 서명이 없고 받은 사람이 아직 적은 새 파일이라, Windows가 잘 모르는 파일이라고 알려 주는 것입니다. 공개한 파일을 Microsoft Defender로 검사했을 때 위협은 나오지 않았고(2026-12-31), [도우미 소스](https://github.com/servaltullius/Skyrim-Startup-Boost/tree/v1.2.4.0-rc.18/startup/suite/options)도 공개돼 있습니다.

1. 위 링크에서 받은 ZIP인지 확인합니다. PowerShell에서 `Get-FileHash .\Boost-Full-1.2.4.0-rc.18.zip`을 실행해 나온 값이 [체크섬](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/download/v1.2.4.0-rc.18/SHA256.txt)과 같으면(대소문자 무관) 올린 그대로의 파일입니다.
2. 경고 창에서 **추가 정보**를 누른 뒤 **실행**을 누르면 됩니다.

값이 다르거나 백신이 위협 이름을 표시하며 막으면 실행하지 말고 [알려 주세요](https://github.com/servaltullius/Skyrim-Startup-Boost/issues).

**Windows warning.** Windows may show "Windows protected your PC" because the helper has no paid code signature and few people have downloaded it yet. It does not mean a virus was found. If the ZIP matches the checksum above, choose **More info** and then **Run anyway**. If the checksum differs or your antivirus names a threat, do not run it.

### 게임 버전별 가속

Steam판 세 버전만 지원합니다. **1.6.640, GOG, VR과 표에 없는 게임 버전은 지원하지 않습니다.**

| 가속 대상과 시험한 버전 | 1.5.97 | 1.6.1170 | 1.7.104 |
|---|:---:|:---:|:---:|
| **공통 가속** (게임 데이터 로딩) | 확인 | 확인 | 확인 |
| 공통 가속의 파일 읽기, StreamCeilingFix 1.0.2와 함께 | 확인 | 확인 | 확인 |
| 공통 가속의 파일 읽기, StreamCeilingFix 1.0.1과 함께 | 확인 | 확인 | 시험 안 함 |
| **MO2 가속** (MO2 2.5.2) | 확인 | 확인 | 확인 (USVFS만) |
| 폴더 목록 읽기 (CRDW가 없을 때) | 확인 | 확인 | 확인 |
| 없는 파일 확인 | 확인 | 확인 | 확인 |
| Data 목록 나눠 쓰기 | 확인 (게임만) | 확인 | 확인 (게임만) |
| Steam 입력 시작 | 쓰지 않는 게임 | 확인 | 확인 |
| 주소 목록 메모리 ([플러그인 8개](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/docs/RC17.md)) | 시험 안 함 | 확인 | 시험 안 함 |
| 모드 메모리: PGLite 2.6.0 | 확인 | 확인 | 확인 |
| 모드 메모리: Floating Subtitles 3.2.0.1 | 시험 안 함 | 확인 | 시험 안 함 |
| KID 3.4.0 | 확인 | 확인 | 모드 미지원 |
| KID 4.1.0, 5.0.1 (플러그인 조건만) | 확인 | 확인 | 확인 |
| Open Animation Replacer 2.3.6, 3.1.5, 3.1.6, 3.2.0 | 확인 | 확인 | 모드 미지원 |
| Open Animation Replacer 3.0.2 | 확인 | 확인 | 모드 미지원 |
| Open Animation Replacer 3.2.1 | 확인 | 확인 | 확인 (이름 검색) |
| Modex 2.2.1, 3.0.0 | 확인 | 확인 | 모드 미지원 |
| Modex 3.0.2 | 확인 | 확인 | 확인 |
| Photo Mode 1.9.1, 2.0.2, 2.0.3 | 확인 | 확인 | 모드 미지원 |
| Photo Mode 3.0.4 | 확인 | 확인 | 확인 |
| PGLite 2.3.1, 2.4.0, 2.5.0, 2.6.0 | 확인 | 확인 | 확인 |
| CRDW 1.1.4 | 확인 | 확인 | 모드 미지원 |
| CRDW 1.1.5 | 모드 미지원 | 확인 | 모드 미지원 |
| SKSE Menu Framework 3.23, 3.24 | 확인 | 확인 | 확인 |
| Wheeler 1.2, ctd-fix 1.0.1 | 확인 | 확인 | 모드 미지원 |
| Wheeler Refined 1.3.4 | 확인 | 확인 | 확인 |
| Race Distribution Framework 1.5.1, 1.5.6, 1.5.8 (PGLite 필요) | 확인 | 확인 | 모드 미지원 |
| Race Distribution Framework 1.6.0 (PGLite 필요) | 확인 | 확인 | 확인 |
| Faster Cell Lookup 1.6 | 확인 | 확인 | 모드 미지원 |
| Faster Cell Lookup 1.7.1, 1.7.2 | 확인 | 확인 | 확인 |
| Compass Navigation Overhaul 2.2.0 | 확인 | 확인 | 모드 미지원 |

- **확인**은 게임에서 작동한 것을 봤다는 뜻입니다. 줄어든 시간을 뜻하지는 않습니다. Data 목록 나눠 쓰기는 이 판의 본체 1.2.4.0으로, 폴더 목록 읽기는 본체 1.2.3.15로, 공통 가속의 세 줄은 본체 1.2.3.14로, Data 목록을 뺀, 없는 파일 확인부터 모드 메모리까지의 다섯 줄은 본체 1.2.3.13으로, RC 12부터 켜지는 가속은 본체 1.2.3.11로 확인했습니다. 나머지는 1.2.3.8이나 1.2.3.9로 확인했고, 그 처리는 이 판에서도 같습니다.
- 결과 화면의 **비교만**은 오류가 아닙니다. 가속할 것이 하나뿐이라 첫 비교에 쓰였다는 뜻입니다. 1.5.97의 원래 데이터를 쓰면 SKSE Menu Framework의 글꼴이, 덮어쓰기 그림이 한 장이면 Photo Mode 1.9.1부터 2.0.3까지가 이렇게 나올 수 있습니다.
- **모드 미지원**은 적힌 모드 버전이 그 게임 버전에서 로드되지 않는다는 뜻입니다. 이 가속을 빼도 같습니다. 모드의 다른 버전은 다를 수 있으니 모드 페이지에서 확인하세요.

**1.7.104와 Compass Navigation Overhaul 2.2.0.** 이 모드 버전은 1.7.104에서 작동하지 않으므로 MO2에서 끄는 것이 좋습니다. 켜 두면 SKSE가 게임을 끝낼지 묻고, **아니요**를 누르면 계속 실행됩니다. RC 7까지는 이때 게임이 꺼졌습니다.

**1.5.97이나 1.6.1170에서 모드가 많다면 [CRDW](https://www.nexusmods.com/skyrimspecialedition/mods/186434)를 함께 쓰세요.** 게임이 시작할 때 Data 폴더의 파일을 하나씩 확인하는 시간을 줄여 줍니다. 낱개 파일이 22만 개인 1.6.1170 대형 모드팩에서 메뉴를 조작할 수 있을 때까지 CRDW가 없으면 80.4초, 있으면 58.8초였습니다(PC 한 대에서 RC 14의 본체로 한 번씩 측정). RC 16부터는 CRDW가 없을 때의 시간도 줄이므로 차이는 이보다 작습니다. 그래도 이 모드팩에서는 CRDW를 켠 쪽이 대체로 더 빨랐습니다. 1.5.97에서는 비교하지 않았습니다. 1.5.97에는 CRDW SE, 1.6.1170에는 CRDW AE를 받으세요. `CRDW.ini`에 적을 설정은 [설치 안내](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/options/Full.md)에 있습니다.

**모드를 업데이트해도 공통 가속은 유지됩니다.** 모드별 가속은 모드 DLL의 관련 코드가 바뀌면 꺼지고, 모드는 원래 방식으로 작동합니다. KID 3.4.0, Open Animation Replacer 3.0.2의 프로젝트 연동, Compass Navigation Overhaul 2.2.0, Wheeler ctd-fix 1.0.1의 아이콘 색 변환은 확인한 파일에서만 켜지므로 어떤 업데이트든 하면 꺼집니다. Faster Cell Lookup은 표의 세 버전에서만 켜집니다. 그 사이의 업데이트에서는 계속 켜지고, 1.7.2보다 새 버전으로 바꾸면 꺼집니다. 표에 없는 모드 버전은 확인하지 않았습니다. 1.5.97과 1.7.104의 모드별 가속은 작은 시험 구성에서만 확인했습니다. 1.6.1170의 Open Animation Replacer 3.1.5·3.1.6·3.2.0, Photo Mode 2.0.2, Race Distribution Framework 1.5.1, PGLite 2.3.1·2.4.0, Faster Cell Lookup 1.7.1도 그렇습니다. 내 게임에서 무엇이 작동했는지는 도우미의 결과 화면에 나옵니다.

**많이 쓰지만 가속하지 않는 버전.** SKSE Menu Framework 3.18과 Modex 1.2.3은 내부 구조가 달라 이 가속이 꺼집니다. SKSE Menu Framework 3.8과 3.13-Hotfix2에는 게임 글꼴을 읽는 기능이 없고, Compass Navigation Overhaul 2.1과 2.1.1에는 2.2.0의 시작 대기가 없어서 줄일 시간이 없습니다. KID 4.0.6은 줄어드는 시간이 너무 작아 지원을 더하지 않았습니다. Wheeler Refined 1.3.3.0은 구조가 달라 켜지지 않으니 1.3.4를 쓰세요. 모두 모드는 그대로 작동하고 공통 가속은 유지됩니다.

**1.6.1170에서 Wheeler 1.2나 ctd-fix 1.0.1을 쓴다면.** 세이브를 불러올 때 로딩 화면이 끝나지 않거나 게임이 꺼질 수 있습니다. 두 판이 같은 자리에서 메모리를 모자라게 잡아서 나는 Wheeler의 문제입니다. Wheeler 1.2에서는 Boost를 빼도 같았습니다. ctd-fix 1.0.1은 시험한 재로드 네 번 가운데 한 번 멈췄습니다(SKSE 2.2.8에서 세 번 정상, 2.2.6에서 한 번 멈춤). Wheeler Refined 1.3.4에는 이 결함이 없습니다. 1.5.97에는 해당하지 않습니다.

**Wheeler 1.2 and ctd-fix 1.0.1 on 1.6.1170.** Loading a save can hang or close the game because both versions of Wheeler allocate too little memory in the same place. With Wheeler 1.2 it also happened without Boost. With ctd-fix 1.0.1 one of four test loads hung (three passed with SKSE 2.2.8, one hung with 2.2.6). Wheeler Refined 1.3.4 does not have this flaw. 1.5.97 is not affected.

**On 1.5.97 or 1.6.1170 with many mods, use [CRDW](https://www.nexusmods.com/skyrimspecialedition/mods/186434) next to Boost.** It shortens the check of every file in the Data folder at the start. In a large 1.6.1170 modpack with 220,000 loose files it took 80.4 seconds until the menu could be used without CRDW and 58.8 seconds with it, each measured once on one PC with the core of RC 14. RC 16 and later also shorten the start without CRDW, so the difference is smaller now. In this modpack the start with CRDW was still usually faster. We did not compare on 1.5.97. Get CRDW SE for 1.5.97 and CRDW AE for 1.6.1170. The [guide](https://github.com/servaltullius/Skyrim-Startup-Boost/blob/v1.2.4.0-rc.18/startup/suite/options/Full.md) lists the settings for `CRDW.ini`.

**Supported versions.** Only Steam 1.5.97, 1.6.1170 and 1.7.104 are supported. 1.6.640, GOG and VR are not. In the table, 확인 means it worked in game, and 모드 미지원 means that mod version itself does not load on that game version, with or without this boost. Compass Navigation Overhaul 2.2.0 does not work on 1.7.104, so disable it. If you leave it enabled, SKSE asks whether to exit, and **No** continues. Up to RC 7 the game closed instead. The three rows of 공통 가속 (the common boost, and its file reads next to StreamCeilingFix) were checked with core 1.2.3.14. The row 폴더 목록 읽기 (the folder lists without CRDW) was checked with core 1.2.3.15. The row Data 목록 나눠 쓰기 (the shared list of Data) was checked with the core of this version, 1.2.4.0. 확인 (게임만) there means that only the game got the list. The five rows from 없는 파일 확인 (absent files) to 모드 메모리 (plugin memory) were checked with core 1.2.3.13. 쓰지 않는 게임 means that this game version does not use Steam Input, and 시험 안 함 means not tested. The boosts that RC 12 turned on were checked with core 1.2.3.11. The others were checked with 1.2.3.8 or 1.2.3.9 and work the same way in this one. **Compared only** on the result screen is not an error. There was only one thing to boost, and the first comparison used it. This can happen to the fonts of SKSE Menu Framework with the original data files of 1.5.97, and to Photo Mode 1.9.1 to 2.0.3 with a single overlay picture. After a mod update the common boost stays on. The boost for that mod turns off if the related code changed, and the mod then works as usual. The KID 3.4.0 index, the Open Animation Replacer 3.0.2 project integration, the Compass Navigation Overhaul 2.2.0 boost and the icon color conversion for Wheeler ctd-fix 1.0.1 need the exact tested file, so any update turns them off. Faster Cell Lookup works with the three versions in the table. It stays on when you update from one of them to another and turns off with anything newer than 1.7.2. All mod boosts on 1.5.97 and 1.7.104 were checked only in small test setups. On 1.6.1170 the same goes for Open Animation Replacer 3.1.5, 3.1.6 and 3.2.0, Photo Mode 2.0.2, Race Distribution Framework 1.5.1, PGLite 2.3.1 and 2.4.0 and Faster Cell Lookup 1.7.1. SKSE Menu Framework 3.8, 3.13-Hotfix2 and 3.18, Modex 1.2.3, KID 4.0.6, Wheeler Refined 1.3.3.0 and Compass Navigation Overhaul 2.1 and 2.1.1 get no dedicated boost. For Refined, use 1.3.4. The mods and the common boost keep working.

[RC 17 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.4.0-rc.17) · [RC 16 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.15-rc.16) · [RC 15 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.14-rc.15) · [RC 14 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.13-rc.14) · [RC 13 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.12-rc.13) · [RC 12 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.11-rc.12) · [RC 11 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.9-rc.11) · [RC 10 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.9-rc.10) · [RC 9 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.8-rc.9) · [RC 8 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.8-rc.8) · [RC 7 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.6-rc.7) · [RC 6 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.6-rc.6) · [RC 5 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.6-rc.5) · [RC 4 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.6-rc.4) · [RC 3 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.5-rc.3) · [RC 2 Full](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.4-rc.2)

## 이전 배포판 · Test 7

**[1.2.3.2 Test 7 시험판 다운로드](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.2-test.7)** · Steam 1.5.97 / 1.6.1170 / 1.7.104 · SKSE64 2.0.20 / 2.2.8 / 2.3.1

- **전체 구성**은 **Boost-Full-Test7.zip** 하나입니다. 게임과 MO2 밖에 풀고 안의 **-MO2.zip**만 MO2에 설치하세요. 동봉된 BoostManager.exe(TEST 05)로 MO2 Refresh와 USVFS 2P.1을 적용합니다. 기존 옵션이 5/5면 본체만 교체하세요.
- **본체만** 쓰려면 **Skyrim-Startup-Boost-SKSE-1.2.3.2-test.7-MO2.zip**을 설치하세요. 한 가지 옵션만 필요하면 MO2 또는 USVFS 단독 관리자를 별도로 받으세요. 옵션은 검증된 MO2 2.5.2 환경에서만 사용하며 같은 MO2의 모든 프로필에 영향을 줍니다.
- 프로필과 ESS·SKSE 저장 쌍을 백업하고 복제 프로필에서 이전 본체를 끈 뒤 새 모드로 설치하세요. 1.7.104에서 Modex를 쓴다면 [ModexCells]의 Enabled를 0으로 두는 것을 권합니다.

[설치와 제한 사항 / Core](startup/suite/docs/Test7.md) · [옵션 설치와 복구 / Options](startup/suite/options/Options7.md) · [빌드 / Build](BUILD-BOOST.md) · [실측 / Results](verification/suitePhase3/RESULTS.md#1232-test-7-격리-검증)

Use a matching Address Library, SKSE with scripts and VC++ x64 14.50+. Full includes both optional MO2 components and the same standalone SKSE ZIP. Extract Full outside the game and MO2, then install only the inner -MO2.zip via MO2. Restore the optional components before updating MO2. The 11 isolated save/reload and exit tests used stock MO2. Large-load-order performance and long-term stability may vary.

### 이전 Test 6 실측

공식 MO2 2.5.2 및 USVFS를 사용한 한 PC의 [실측](verification/suitePhase3/test6.json)에서 미사용 272.288초, 본체 단독 97.274초였습니다. 각 1회 결과이며 첫 세이브 로드는 19.590초에서 20.666초로 늘었습니다.

외부 모드가 없거나 업데이트로 코드 구조가 바뀌면 일부 연동이 꺼질 수 있습니다. 원본을 변경하거나 낮은 버전으로 교체할 필요가 없습니다. [실측 19회](verification/suitePhase3/full1231.json) 중 8회가 60초 미만이었습니다. 이 결과는 별도 MO2 옵션이 적용된 한 PC의 기록이며 성능을 보장하지 않습니다. 기존 반복 로드·강제 이동 충돌과 KID 집계 편차를 유의하세요. 이상이 생기면 시험을 중단하고 로그를 보존하세요.

## 개발 기록

아래는 과거 실험과 개인용 구성에 대한 기록입니다. 현재 설치 안내는 위 링크를 사용하세요. 기록에 나오는 개인용 ZIP과 시험판 ZIP, 글 초안은 공개하지 않았습니다.

## Skyrim 시작 시간 개선 실험

## 넥서스 1차 베타 후보 · ActiveStartupSuite 1.2.0 Beta 1

기존 12개 모듈과 OAR 초기 탐색·기본 프로젝트 가속을 DLL 하나로 통합했다. Steam 1.6.1170과 SKSE 2.2.8용이며 OAR는 선택 사항이다. 검증한 OAR 3.0.2.0에서만 관련 기능을 적용한다. 모드 관리자용 로컬 ZIP은 `SkyrimStartup/dist/ActiveStartupSuite-AE1170-v1.2.0-beta.1-83110D20AA.zip`이다. 공개 업로드는 하지 않았다.

같은 DLL에서 파일 조회 재사용만 켜고 끈 결과, OAR 파싱은 평균 3.718초에서 2.568초로 줄었다. 메뉴 준비는 평균 87.651초와 87.474초로 두 쌍의 방향이 달랐다. 첫 로드는 평균 23.559초와 23.497초였다. 다른 환경에서의 개선은 확인하지 않았다.

[설치와 복구](startup/suite/docs/Beta1.md) · [실게임 비교와 한계](verification/suiteBeta1/RESULTS.md) · [ZIP 명세](verification/suiteBeta1/package.json)

## 이전 개발판 — ActiveStartupSuite 1.1.0

Skyrim Steam 1.6.1170과 SKSE 2.2.8용 단일 DLL에 12개 모듈을 통합했다. 검증한 원본 KID와 CNO에서 키워드 분배와 초기 대기를 줄인다. 외부 모드 DLL과 MO2의 USVFS는 교체하지 않는다.

같은 프로필의 MO2 시작부터 메뉴 입력 준비까지 기존 팩 평균 166.643초, 1.0.0 평균 124.583초, 1.1.0 평균 **94.856초**였다. 조건마다 2회다. 1.1.0은 뒤에 측정했고 시작 직전 CPU 부하가 낮았다. 캐시를 재사용했으며 첫 로드 13초 지연은 재현되지 않았다. 90초까지 4.856초가 남았다.

로컬 시험판 `ActiveStartupSuite-AE1170-v1.1.0-22B193D03B.zip`은 빌드 루트의 `SkyrimStartup/dist`에 있다. [설치 안내](startup/suite/docs/README.md) · [검증 기록](verification/suitePhase2/RESULTS.md) · [패키지 명세](verification/suitePhase2/package.json)

[OAR 실험판 1.2.0.1](verification/suiteOar/RESULTS.md)은 별도 시험에서 1.1.0 평균 104.146초, 가속판 평균 **93.244초**를 기록했다. 기본 남녀 프로젝트 생성은 평균 6.217초 줄었고 90초 목표까지 3.244초가 남았다. 각 2회 측정이며 동순위 애니메이션의 실제 선택은 미검증이다. `-OarTrial` 전용으로 기존 ZIP에 포함하지 않았다.

[동적 형 변환 캐시 실험 1.2.0.2](verification/suiteCast/RESULTS.md)에서 OAR 기준판 대비 입력 준비 → 데이터 로드가 평균 0.849초 줄었다. 메뉴 준비는 기준판 90.473초, 캐시 적용 91.633초로 전체 개선을 확인하지 못했다. 각각 2회 재측정한 값이다. 기본 적용은 보류하고 `-CastTrial` 시험 빌드로 분리했다.

[플러그인 파일 매핑 실험](verification/suiteFiles/RESULTS.md)에서 읽기와 매핑 비용은 원본 평균 0.495초, 전체 매핑 0.639초, 선별 매핑 0.554초였다. 같은 기간 OAR 기준판의 메뉴 준비는 평균 **86.660초**였고 두 매핑 방식은 모두 92초를 넘겼다. 각 2회 측정이며 실행 전후 부하가 달랐다. 원본 읽기를 유지하고 매핑은 별도 시험 빌드에서만 켤 수 있게 했다.

[원본 파일 목록 실험 1.2.0.5](verification/suiteSources/RESULTS.md)은 기존 LoadAccel과 함께 새 목록을 추가할 때 전체 검색을 줄인다. OAR 기준판과 각 3회 비교에서 메뉴 준비 중앙값은 87.766초에서 **86.324초**로 줄었고 첫 세이브 로드는 23.949초에서 24.461초로 늘었다. 세 쌍 중 두 쌍에서 메뉴가 빨라졌다. `-SourceTrial` 전용이며 기본판 적용은 보류했다.

## 이전 개발판 — ActiveStartupSuite 1.0.0

Skyrim 1.6.1170용 단일 SKSE DLL에 자체 모듈 10종을 통합했다. [설치 안내](startup/suite/docs/README.md) · [검증 기록](verification/suitePhase1/RESULTS.md) · [패키저](startup/suite/package_suite.py) · [빌드](startup/trace/build-msvc.ps1)

기존 MO2 환경에서 캐시를 재사용한 고부하 ABBA 4회는 평균 231.333초 → 192.297초였다. 117.031초는 별도의 분리 DLL 10종 기록이다. 첫 세이브 로드는 당시 한 쌍에서 13.024초 더 걸렸다. 공개 라이선스와 소스 제공 방식은 미정이다.

## 개인용 연구 기록

**[135차 실측](verification/moactivity/RESULTS.md)은 완전 종료 후 메뉴 입력까지 평균 44.548초, 최단 44.427초입니다.** [128차 개인용 구성](verification/earlyViews/RESULTS.md)에 Root Builder의 폴더 조회 순서만 바꿔 평균 45.206초에서 0.657초 줄였습니다. 첫 두 번은 별도 검증 실행이었습니다. 10초대까지는 평균 24.548초를 넘게 더 줄여야 합니다.

[작업일지](작업일지.md)

## 다른 프로필을 고려한 시험 구성

[145차 직접 비교](verification/portableClients/RESULTS.md)에서 원래 팩 평균 139.003초, 공통판 103.145초, KID·OAR·SkyPatcher 대상 최적화까지 더하면 64.942초였습니다. 세 모드 구성은 원본 대비 평균 74.061초(53.28%) 단축됐습니다. 같은 설치 경로에서 파일 조건을 판정할 수 있던 6개 프로필이 모두 세 모드 구성 검사에 통과했습니다. 실제 실행한 프로필은 한 개입니다.

[공통 셰이더 캐시 편입 검증](verification/shaderCache/RESULTS.md)에서 145차 31파일 위에 `StartupD3DCache.dll`(보완 빌드 `B404E273…`)을 교대 4쌍(8회) 재측정한 결과 `PBR→Init3D` 평균 2.808초 → 0.344초(−2.465초, 4/4 단축), `게임→입력` 평균 22.787초 → 20.838초(−1.949초, 4/4 단축), 전체 평균 67.580초 → 66.289초(−1.291초 · 중앙값 67.509초 → 65.833초, −1.676초, 3/4 단축)를 확인했습니다. 빈 캐시 최초 생성(84건 저장·불일치 0)과 2회차 재사용(118/118 적중) 실증 후 `core` 계층에 편입한 32파일 구성(공통 24 + 세 모드 8)의 격리 복원 리허설과 실환경 읽기 전용 검사를 통과했습니다.

[검증 기록](verification/shaderCache/RESULTS.md) · [격리 리허설](verification/shaderCache/rehearsal.json) · [읽기 전용 검사](verification/shaderCache/check.json)

## 원래 팩과 직접 비교한 기록

**[126차 개인용 구성](verification/catalogOnly/RESULTS.md)은 원래 팩 평균 145.600초에서 일반 실행 평균 45.866초로 99.734초(68.50%) 줄였습니다.** 원본 두 번의 편차가 컸습니다. 둘 중 빠른 137.507초와 비교하면 평균 91.640초 단축입니다. 시험판 첫 실행은 52.244초, 세 번째부터 잰 세 번의 최단은 45.739초입니다. 126차까지의 전체 최단은 [123차](verification/resourcework/RESULTS.md)의 45.541초입니다.

[작업일지](작업일지.md)

126차에서 MO2 설정 미리 읽기를 제외했습니다. 활성 모드 4,404개와 데이터 플러그인 4,262개를 사용했습니다. MO2와 게임을 완전히 종료한 뒤 재실행했고 Windows 파일 캐시는 유지했습니다. 10초대 목표는 미달입니다. 입력 초기화에서 데이터 알림 처리 종료까지 평균 28.379초가 걸렸습니다. [원래 모드 DLL을 유지한 공통 구성](verification/commonLayer/RESULTS.md)은 별도 비교에서 평균 35.534초를 단축했습니다.

**125차에서 게임 실행 전 MO2가 비정상 종료됐습니다.** Windows가 힙 손상 오류를 기록했습니다. [사건 기록](verification/fullResourceIncident/RESULTS.md)을 확인하세요. 원인은 미확정이며, 121차 개인용 ZIP의 추가 기능인 StartupMetadata는 재검증 전까지 사용을 보류합니다. 122차 공통판에는 이 추가 기능이 없습니다. 125차 배포 파일은 만들지 않았습니다.

## 앞선 121차 기록

**[121차 원본 비교](verification/completeProgress/RESULTS.md)에서 평균 138.127초 → 46.290초로 91.838초(66.49%) 줄었습니다.** MO2와 게임을 완전히 종료하고 같은 바로가기로 시작했습니다. 시험판 첫 실행은 53.487초, 이번 세 번의 일반 실행 최단은 45.963초, [같은 변경의 이전 교차 시험](verification/progress/RESULTS.md) 최단은 45.907초입니다. 10초대에는 아직 도달하지 못했습니다.

[작업일지](작업일지.md)

이 PC의 한 프로필에서 일반 실행의 29.164초가 입력 초기화부터 데이터 알림 처리 종료까지 걸렸습니다. 이번 9회는 모두 정상 종료했습니다. [101차](verification/phaseCore/RESULTS.md)와 [104차 예비 시험](verification/shareddirs/INCIDENT.md)에 발생한 정체의 원인은 미확정입니다. 자동 입력과 시험 세이브로 확인했습니다. 실물 키보드·장기 플레이·다른 팩은 미검증입니다. 시험 모드와 설정은 복구했습니다.

[123차 교차 비교](verification/resourcework/RESULTS.md)에서 Photo Mode와 Floating Subtitles의 리소스 처리를 바꾼 뒤 기존 통합판 평균 47.365초에서 46.007초로 줄었습니다. 최단은 45.541초입니다. 이 두 변경은 121차 ZIP에 포함되지 않았습니다.

## 기존 모드 DLL을 유지하는 별도 구성

[122차 공통 구성](verification/commonLayer/RESULTS.md)은 원래 팩 평균 138.187초에서 102.653초로 35.534초(25.71%) 줄였습니다. 기존 모듈 347개와 사진 복사 설정을 유지하고 가상 파일 시스템과 공용 SKSE 모듈·설정을 바꿨습니다. 공통판 ZIP은 121차 통합판과 함께 쓰지 마세요. 다른 모드팩과 PC에서의 효과는 확인하지 않았습니다.

## 113차 기록

**[113차 원본 비교](verification/catalogReady/RESULTS.md)에서 평균 138.072초 → 47.816초로 90.255초(65.37%) 줄었습니다.** MO2와 게임을 완전히 끈 뒤 시작했습니다. 첫 사용은 50.595초, 목록을 두 번 확인한 후 최단은 47.382초였습니다. 10초대 목표까지는 평균 약 27.82초를 더 줄여야 합니다.

[작업일지](작업일지.md)

이 PC의 한 프로필에서 시험한 결과입니다. [101차](verification/phaseCore/RESULTS.md)와 [104차 예비 시험](verification/shareddirs/INCIDENT.md)에서 로딩이 멈춰 각각 시험 게임을 강제 종료했습니다. 113차는 9회 모두 정상 종료했지만 두 정체의 원인과 재발 가능성은 확인하지 못했습니다. 실물 입력과 장시간 플레이, 다른 팩은 미검증입니다. 공용 모드와 설정은 복구했습니다.

## 97차 기록

**[97차 직접 비교](verification/referencePages/RESULTS.md)에서 원래 구성 평균 138.399초 → 일반 실행 평균 48.221초로 90.178초(65.16%) 줄었습니다.** 첫 실행은 52.718초였고, 세 번의 일반 실행은 48.312초·48.078초·48.274초였습니다. 매번 MO2와 게임을 모두 종료한 뒤 SKSE 바로가기로 실행했습니다. Windows 파일 캐시는 유지했습니다. 10초대는 아직 달성하지 못했습니다.

[작업일지](작업일지.md) · [진단 기록 재분석](verification/intervals/RESULTS.md)

이 시험판은 89차 수정본과 직접 빌드한 Engine Fixes 7.0.20을 포함합니다. 폼 조회 변경은 세이브 진입 뒤에도 동작합니다. 상시 설치하지 않았고, 물리 키보드·장기 플레이·다른 모드팩은 미검증입니다. 시험 당시 프로필과 다른 프로필에도 공용 파일이 영향을 줄 수 있습니다.

## 앞선 측정 기록

**[95차 폼 조회 실험](verification/formPages/RESULTS.md)에서 완전 종료 후 최단 47.426초, 세 번 평균 48.030초가 나왔습니다.** 같은 DLL로 기존 표를 사용하면 49.088초였습니다. 새 표는 89차 개인용 ZIP에 포함되지 않았습니다. [96차 함수 분석](verification/nativeFunctions/RESULTS.md)과 [작업일지](작업일지.md)에 검사 조건을 정리했습니다.

**[93차](verification/wholeProgram/RESULTS.md)에서 기존 89차 시험판의 최단 시간이 47.993초로 갱신됐습니다.** 같은 빌드 세 번의 평균은 48.517초였습니다. 64비트 가상 파일 시스템의 빌드 방법을 바꾼 후보는 평균 48.733초여서 제외했습니다. 원래 모드팩과 직접 비교한 결과는 아래 90차입니다.

[작업일지](작업일지.md) · [90차 직접 비교](verification/referenceBranches/RESULTS.md)

**90차에서 원래 모드팩 평균 137.386초가 시험판 일반 평균 48.829초로 줄었습니다.** 처음 두 번은 52.938초, 50.576초였고 일반 실행 최단은 48.705초입니다. 기존 모드팩과 비교해 88.558초, 64.46% 줄었습니다. 10초대 목표는 달성하지 못했습니다. 별도 CPU 진단 한 번은 Forms 가속이 켜지지 않아 58.334초 걸렸습니다.

최초 89차 ZIP 중 끝자리가 `79149C8553`이면 사용하지 마세요. 수정본(끝자리 `E35213FA72`)은 추가 기능의 USVFS 검사값을 실제 측정한 빌드와 일치시켰습니다.

## 앞선 직접 비교

[작업일지](작업일지.md) · [86차 전체 실측](verification/referenceCompiled/RESULTS.md)

**86차에서 기존 모드팩 평균 139.826초가 시험판 평균 50.209초로 줄었습니다.** 단축량은 89.618초, 64.09%입니다. 첫 실행은 53.992초입니다. 이 시점에 가장 빠른 단일 기록은 [82차의 48.722초](verification/reuseLocal/RESULTS.md)입니다. 두 실험의 차이는 합산하지 않았습니다.

**[78차 실측](verification/referenceLatest/RESULTS.md)에서 완전 종료 후 평균 136.726초가 49.795초로 줄었습니다.** 첫 사용은 55.834초, 일반 실행 세 번 중 최단은 49.043초입니다. 10초대 목표에는 도달하지 못했습니다. 활성 모드 4,404개와 데이터 플러그인 4,262개를 유지하고 MO2 생성부터 로딩 종료와 입력 폴링 확인 중 늦은 시각까지 측정했습니다. Windows 파일 캐시는 유지했습니다.

**69차와 그 이전의 Forms 0.1.0이 포함된 개인용 패키지는 사용을 보류하세요.** [게임이 시작 중 종료되는 문제](verification/unified/INCIDENT.md)가 확인됐습니다. 이미 적용한 시험판은 해당 버전의 복원 도구로 먼저 복원하세요.

[76차 해시](verification/unified/package.json) · [후속 실험](startup/README.md)

[85차](verification/compilerLocal/RESULTS.md)에서 새로 빌드한 DLL 5개를 같은 세션에서 대조해 반복 시작 평균이 51.923초에서 50.708초로 줄었습니다. 앞선 78차와 별도로 진행한 비교입니다.

76차 수정본에서도 실행마다 선택 기능이 켜진다는 보장은 없습니다. [80차 한 실행](verification/reusePilot/RESULTS.md)에서 Forms가 원래 조회로 돌아가 약 8초가 더 걸렸고 게임은 메뉴까지 진행했습니다. 시험판은 MO2의 다른 프로필에도 영향을 주는 공용 파일을 포함합니다. 일상용 환경에 상시 적용하지 않았습니다.

[69차 비교 기록](verification/jointLoad/RESULTS.md)과 아래 이전 실험은 측정 이력으로 보관합니다.

## 이전 실험

**36차 원본 비교에서 MO2 실행부터 조작 준비까지 평균 135.109초에서 56.351초로 줄었습니다.** 10초대 목표는 아직 달성하지 못했습니다. 활성 모드 4,404개, 활성 플러그인 4,262개를 유지했습니다. 셰이더 캐시 생성은 58.098초였고 재부팅 후 다른 측정에서는 반복 실행이 약 64초였습니다. 해당 PC의 여러 최적화를 묶은 수치입니다.

[적용 및 복원](startup/kit/README.md) · [구성 검사](verification/kit/RESULTS.md) · [원본과 교차 비교 및 세이브 확인](verification/reference/RESULTS.md)

[시작 중 코어 배정과 복원](verification/placement/RESULTS.md) · [측정 근거가 된 CPU 기록](verification/launcher/RESULTS.md)

60차에서 49차 조합에 시작 중 코어 배정을 추가하자 같은 빌드의 세 쌍 모두 빨라졌습니다. 평균 61.147초에서 57.685초로 줄었고 최단은 55.762초였습니다. MO2와 게임을 매번 완전히 종료하고 Windows 파일 캐시는 유지했습니다. 이 버전의 사용은 보류합니다.

[동일 빌드에서 두 가속 기능을 켜고 끈 실측](verification/integrated/RESULTS.md)

49차에서 두 기능을 함께 켜면 조작 준비까지 61.829초에서 61.076초가 됐습니다. 3쌍 중 2쌍에서 빨라졌습니다. 위의 36차와는 측정 시점과 시스템 부하가 다릅니다. 두 시험 결과의 단축량을 합산할 수 없습니다. 이 버전의 사용은 보류합니다.

| 조사 | 결과 |
|---|---|
| [작은 INI에서 누락된 숫자 키 판정](verification/jointLoad/RESULTS.md) | 기존 조회 5,870건과 대조한 뒤 생략했습니다. Data INI 처리 시간은 평균 0.757초에서 0.290초로 줄었습니다. |
| [플러그인 레코드 미리 압축 해제](verification/inflate/RESULTS.md) | 추가 메모리 약 720 MiB를 썼지만 세 쌍 중 두 쌍에서 느려져 제외했습니다. |
| [파일 요청과 압축 해제](verification/filecost/RESULTS.md) | 데이터 로더에서 파일이 없다는 응답을 받은 209,747건에 1.62~1.64초가 걸렸습니다. 폼 레코드 압축 해제는 첫 45초 중 약 0.82초였습니다. |
| [입력 초기화 뒤 코어 배정](verification/handoff/RESULTS.md) | 데이터 로더가 생기기 전까지 배정을 연장해도 두 쌍에서 전체 시간이 늘어 제외했습니다. |
| [경로 규칙 병렬 판정](verification/patterns/RESULTS.md) | 93,865건의 결과를 대조한 뒤 순서대로 적용했습니다. PGLite의 처리 시간은 평균 2.859초에서 2.455초로 줄었습니다. 전체 시간 차이에는 앞 구간의 변동도 포함됩니다. |
| [데이터 로더와 다른 스레드](verification/workload/RESULTS.md) | 알림 전체 19.432초 중 로딩 스레드 CPU 시간은 15.224초였다. 다른 스레드에서 겹쳐 실행한 작업을 확인했다. |
| [MO2 자동 목록 검증](verification/mapper/RESULTS.md) · [사용법](startup/walkcache/ADDON.md) | 목록 두 세대가 일치할 때만 재사용했다. 시작 전 검사 포함 평균 57.252초에서 56.486초로 줄었고 최단은 55.949초였다. |
| [SKSE 초기화 중 코어 배정](verification/earlyCore/RESULTS.md) | 60차가 적용되기 전 구간까지 배정을 확장해 56.886초에서 56.442초로 줄었습니다. |
| [리소스 목록 재사용](verification/walkcache/RESULTS.md) | 새로 생성한 목록 220,622건의 순서를 대조했습니다. 시작 전 검사 포함 평균 57.251초에서 55.739초로 줄었습니다. 기존 캐시는 유지했고 60차 시험판에 포함하지 않았습니다. |
| [초기화 우선순위](verification/schedule/RESULTS.md) · [로딩 화면 대기](verification/pacing/RESULTS.md) · [시작 중단과 복원](verification/pacing/INCIDENT.md) | 로딩 화면의 스레드 CPU 시간은 30.391초에서 3.089초로 줄었습니다. 전체 시작 시간은 두 실험에서 개선을 확인하지 못했습니다. |
| [이미 읽은 디렉터리 공유](verification/stream/RESULTS.md) · [전수 대조 실패](verification/indexed/RESULTS.md) · [실제 경로 재검사](verification/checked/RESULTS.md) | 파일 접근 차이를 걸러낸 뒤 전체 시간을 비교했습니다. 59.864초에서 59.843초로 차이가 작아 제외했습니다. |
| [파일 속성](verification/attributes/RESULTS.md) · [그래픽 초기화와 폴더 탐색](verification/graphics/RESULTS.md) | 재사용 대상이 부족하거나 시작이 오히려 늦어져 두 변경 모두 제외했습니다. |
| [애니메이션 사전 읽기](verification/watch/RESULTS.md) · [MO2 폴더 조회](verification/catalog/RESULTS.md) | 단독 시험에서 각각 1.88초와 2.16초 단축됐습니다. [함께 사용한 결과](verification/integrated/RESULTS.md)에는 0.75초 차이가 나타났습니다. |
| [시작 구간별 CPU 표본](verification/native/RESULTS.md) · [대기 개선](verification/wait/RESULTS.md) | 데이터 로딩 중 메인 스레드 CPU 시간이 평균 40.305초에서 2.992초로 줄었습니다. 해당 구간의 경과 시간은 평균 0.923초 줄었습니다. |
| [파일 캐시와 키워드 차이](verification/stat/RESULTS.md) · [셰이더 재검증](verification/shaderReview/RESULTS.md) | 원본에서도 발생한 집계 변동과 재부팅 후 셰이더 차이를 조사했습니다. |
| [폴더 병렬 조회](verification/bulk/RESULTS.md) · [경로 변환](verification/paths/RESULTS.md) · [삭제 이력](verification/tracked/RESULTS.md) | 일관된 전체 시간 단축이 없어 기본 조합에서 제외했습니다. |
| [게임 내 폴더 순회 계측](verification/loose/RESULTS.md) | 대조 실행 도중 종료되어 빌드를 중단하고 파일을 복원했습니다. 개인 시험용 ZIP에 들어 있지 않습니다. |

실제 원본과 비교한 36차를 소개하는 글은 초안만 쓰고 게시하지 않았습니다. 개인 시험용 ZIP은 배포용 파일이 아닙니다.

## 이전 실험 기록

**[7차 SKSE 플러그인별 시작 시간 실측](verification/dispatch/RESULTS.md)** · [283개 수신자 전체 표](verification/dispatch/listeners.csv) · [수집과 재검증](startup/dispatch/README.md)

3차 통합판으로 세 번 실행해 데이터 준비 알림의 약 68~70%가 여섯 플러그인에 집중되는 것을 확인했습니다. Wheeler와 Modex는 합계 5.24~5.51초를 사용했습니다. 다음 후보는 SVG 아이콘 변환 결과와 셀 목록의 재사용입니다. 이번 회차에서는 병목을 측정했고 새 가속 패치를 적용하지 않았습니다.

**[6차 플레이어 참조 등록 실험 결과](verification/children/RESULTS.md)** · [구현과 검증 방법](startup/children/README.md)

플레이어 참조 44,371건을 등록하는 시간이 평균 1.430초에서 0.449초로 줄었습니다. 3차 통합판을 공통으로 사용한 비교에서 MO2 실행부터 메뉴까지는 기준 94.44초, 시험판 94.64초였습니다. 전체 시간 단축은 확인하지 못해 원본을 복구했습니다. 다음 조사 대상으로 데이터 준비 이후 약 31초의 세부 구간과 SKSE 플러그인의 처리 순서를 기록했습니다.

**[5차 데이터 로딩 실험 결과](verification/data/RESULTS.md)** · [대형 참조 검사 코드와 검증 방법](startup/data/README.md)

LoadAccel의 대형 참조 검사 시간은 평균 1.215초에서 0.395초로 줄었습니다. MO2부터 메뉴까지는 3차 통합판 기준 96.19초에서 시험판 98.22초로 늘었습니다. 같은 입력 6,361건의 검색 결과는 모두 일치했지만 전체 시간 개선은 확인되지 않아 시험판은 적용하지 않았습니다.

**[4차 셰이더 캐시 시험 결과](verification/shaders/RESULTS.md)** · [시험 범위와 설치 방법](startup/shaders/README.md)

6회 비교에서 Community Shaders 초기화 구간은 평균 3.45초에서 0.52초로 줄었습니다. MO2부터 메뉴까지는 평균 111.00초에서 114.04초로 늘었고 중앙값은 109.57초에서 107.18초로 줄었습니다. 시스템 부하 변동이 커서 전체 시간 단축은 확인하지 못했습니다. 평소 구성은 그대로 유지했습니다.

**[3차 통합 시험 결과](verification/perf/RESULTS.md)** · [설치와 복구](startup/perf/README.md)

OAR가 애니메이션 폴더를 찾는 작업을 게임 데이터 로딩과 겹쳐 실행했습니다. 같은 환경에서 두 번씩 비교했을 때 MO2 실행부터 메뉴까지 2차판 평균 103.78초, 3차판 평균 97.47초였습니다. OAR 초기 작업은 평균 4.51초에서 1.30초로 줄었습니다. 원래 모드팩은 복구했고 80초 목표에는 도달하지 못했습니다.

**[2차 통합 시험 결과](verification/batch/RESULTS.md)** · [설치와 원상복구](startup/batch/README.md)

OAR의 애니메이션 등록과 SkyPatcher 주문 처리를 함께 개선했습니다. 첫 통합판 기능을 유지하고 같은 도구로 비교한 결과, MO2 실행부터 메뉴까지 평균 110.19초에서 99.70초로 줄었습니다. 개선판 두 번의 실측은 101.41초와 97.98초입니다. 모든 시험용 변경은 회수했습니다.

**[네 가지 개선을 함께 적용한 실게임 비교](verification/joint/RESULTS.md)** · [설치와 원상복구](startup/joint/README.md)

CNO, KID, INI 읽기, MO2의 USVFS를 함께 시험했습니다. MO2를 닫은 상태에서 메인 메뉴까지 원본 두 번의 평균은 140.89초, 통합판 두 번의 평균은 109.27초였습니다. 통합판으로 테스트 세이브와 나침반 HUD를 확인한 뒤 원본을 복원했습니다. 바깥 ZIP은 수동 설치용입니다. MO2 공통 DLL과 안쪽 모드 ZIP을 구분해 주세요.

**[나침반 플러그인의 6초 대기 제거와 실게임 비교](verification/compass/RESULTS.md)** · [호환 조건과 복구](startup/compass/README.md)

Compass Navigation Overhaul 2.2.0의 초기 대기를 제거했습니다. 원본과 시험판을 두 번씩 실행해 플러그인 사이의 간격이 6.003초에서 약 0.002초로 줄어든 것을 확인했습니다. 전체 메뉴 도착 시간에는 시스템 부하에 따른 변동이 컸습니다.

**[SkyPatcher 주문 처리 시간 단축 실험](verification/io/RESULTS.md)** · [MO2 설치용 로컬 ZIP과 호환 조건](startup/spell/README.md) · [초기 읽기와 탐리엘 분석](verification/io/IO.md)

Spell Absorption Rework의 주문 설정을 정리해 SkyPatcher 주문 처리 중앙값을 8.25초에서 3.35초로 줄였습니다. MO2 시작부터 메뉴까지는 130.49초에서 129.56초로 측정됐고 비교 순서에 따라 결과가 달랐습니다. 시험판은 기존 주문 INI와 버전이 일치하는 모드팩에서만 테스트하세요.

**[플러그인별 로딩 시간과 Tamriel 초기화 실측](verification/trace/RESULTS.md)** · [4,064개 파일별 시간](verification/trace/file.csv) · [월드스페이스별 시간](verification/trace/world/worlds.csv) · [계측기 소스와 사용법](startup/trace/README.md)

계측 두 번의 구간 중앙값 33.33초 중 파일별 로드 호출이 8.82초, 초기화가 6.96초였습니다. 별도 진단에서 Tamriel 초기화 한 번이 3.82초를 차지했습니다. 이번 결과는 병목 측정이며 가속 효과는 확인되지 않았습니다. 테스트 프로필을 원상복구했습니다.

[USVFS tkl.2와 SkyrimFastCRC 실게임 7회 측정](verification/early/RESULTS.md) · [파일 조회 실험](verification/lookup/RESULTS.md) · [tkl.2 설치와 복구](startup/lookup/README.md)

같은 KID 시험판을 사용했을 때 MO2에서 게임 생성까지 중앙값은 기존 18.16초, tkl.2 15.23초였습니다. 전체 메뉴 도착은 각각 139.75초, 132.07초였고 비교 순서에 따라 결과가 엇갈렸습니다. tkl.2에 CRC를 더한 경우는 133.19초였습니다. 원본을 복구했고 상시 적용하지 않았습니다.

2026-12-12에 [Faster USVFS 수정판으로 모드팩을 4회 실행한 결과](verification/mo2/RESULTS.md)를 추가했습니다. 같은 KID 시험판을 사용했을 때 MO2 시작부터 게임 생성까지 중앙값은 17.34초에서 16.20초, 메인 메뉴까지는 140.62초에서 134.04초였습니다. CPU 부하 차이로 전체 단축 폭은 불확실합니다. [대형 팩용 x64 시험판과 복구 안내](startup/mo2/README.md)를 확인하세요.

2026-12-12에 측정한 [모드팩 시작 시간과 KID 시험 결과](verification/startup/RESULTS.md), [시험판 사용법과 빌드](startup/README.md)를 별도로 정리했습니다. 이 시험에는 아래 CRC 플러그인을 사용하지 않았습니다.

## SkyrimFastCRC 1.0.0

Skyrim AE 1.6.1170.0용 실험적 SKSE 플러그인입니다. 엔진이 해시 테이블을 조회할 때 사용하는 **8바이트 키의 CRC32 계산**을 최적화합니다. 4바이트 최적화는 실험 옵션이며 기본적으로 꺼져 있습니다. 문자열 처리, 가변 길이 버퍼, 스크립트 예산, 물리, 그래픽 설정은 그대로 유지합니다.

## 설치와 해제

1. **1.6.1170.0**용 SKSE와 해당 버전의 Address Library가 필요합니다. 런타임에 맞는 Microsoft Visual C++ x64 재배포 패키지도 필요합니다.
2. 설치용 ZIP은 공개하지 않았습니다. [빌드 재현](#빌드-재현)의 방법으로 `SkyrimFastCRC.dll`을 만들고, MO2에서 새 모드의 `SKSE/Plugins` 폴더에 넣은 뒤 원하는 프로필에서 활성화합니다. 필요한 파일은 이 DLL 하나입니다. ESP, INI, 스크립트는 없습니다.
3. SKSE로 실행하고 문서 폴더의 `My Games/Skyrim Special Edition/SKSE/SkyrimFastCRC.log`를 확인합니다. 기본 설정의 예상 출력은 `DataLoaded: entry checks, 32-bit=false, 64-bit=true`입니다. `skipped` 항목은 적용되지 않았습니다.
4. 해제하려면 게임을 완전히 종료한 후 MO2에서 모드를 끄면 됩니다. EXE 파일과 세이브에 패치를 기록하지 않습니다.

## 분석 근거

설치된 실행 파일과 로컬 분석 자료에 동봉된 원본의 SHA-256이 같습니다. 분석에는 로컬에서 이미 준비된 1.6.1170.0 분석 이미지를 사용했습니다. 게임 이미지와 원본 함수의 기계어는 패키지에 포함하지 않습니다.

| 키 크기 | Address Library ID | 함수 RVA | RET 포함 크기 | 정적 직접 호출 후보 |
|---|---:|---|---:|---:|
| 4바이트 | 68220 | `0xCC83E0` | 110 | 910 |
| 8바이트 | 68221 | `0xCC8460` | 198 | 1,488 |

두 함수는 같은 CRC 표(`0x19A2660`)를 읽습니다. `RCX`가 출력 포인터이고 `EDX` 또는 `RDX`가 키입니다. 32비트 결과를 출력 주소와 `EAX`에 남깁니다. `0x175826` 및 `0x149B3F`의 호출 뒤에는 반환된 해시와 버킷 수에서 1을 뺀 값을 AND하는 코드가 있습니다. 호출 후보 수는 .text 영역의 E8 상대 주소를 센 값으로, 게임 중 호출 빈도를 뜻하지 않습니다.

원본은 시드 0과 반사 다항식 `0xEDB88320`을 사용하고 최종 비트 반전을 하지 않습니다. 각 바이트의 기여분과 뒤에 붙을 0바이트 수에 따라 미리 표를 만들어 두면, 앞의 결과를 기다리지 않고 각 위치를 독립적으로 읽을 수 있습니다. [CRC.h](src/CRC.h)는 이 성질을 이용해 8 KiB의 읽기 전용 표를 컴파일 시 생성합니다. 호출마다 할당, 잠금, 통계 기록은 없습니다. 추가 표와 분기 비용이 있어 실제 효율은 CPU와 호출 패턴에 따라 달라집니다.

## 적용 조건과 검증

- [Plugin.cpp](src/Plugin.cpp)에서 런타임 버전을 확인하고 SKSE의 `kPostPostLoad` 시점에 적용합니다. [Guard.h](src/Guard.h)에 저장한 RVA, 진입부, 함수 전체의 FNV-1a 값이 맞는 함수만 처리합니다. 앞서 같은 함수를 수정한 플러그인이 있으면 해당 함수를 건너뜁니다. 다른 모드가 나중에 덮어쓸 가능성은 남습니다.
- 적용 전 원본 엔진 함수를 직접 호출해 새 계산값과 대조합니다. 첫 명령 5바이트만 바꾸고 뒤 3바이트를 보존합니다. 적용 후 같은 엔진 진입점에서 다시 비교합니다. 실패하면 자신이 쓴 진입점에 한해 원상복구를 시도합니다.
- 시작 시 소요 시간을 비교하려면 테스트 모드에 빈 파일 `SKSE/Plugins/SkyrimFastCRC.benchmark`를 추가하고 재실행합니다. 엔진 진입점을 통해 패치 전후 각각 131,072회씩 11번 호출한 중앙값을 로그에 남깁니다. 4바이트 경로까지 시험하려면 별도 파일 `SKSE/Plugins/SkyrimFastCRC.enable32`가 필요합니다. 두 옵션은 모두 기본 ZIP에서 제외했습니다.
- [독립 테스트 결과](verification/checks.txt)는 느린 비트 단위 기준 구현과 2,003,076건이 일치했습니다. 각 바이트의 256개 값, 경곗값, 무작위 입력, 출력 양옆의 메모리와 패치 조건을 검사했습니다.
- [원본 기계어](verification/image.txt)와 [빌드한 DLL의 기계어](verification/dll.txt)를 Unicorn에서 각각 11,266건 실행했습니다. 두 경우 모두 독립적인 zlib 계산과 일치했고 출력 경계와 레지스터 검사를 통과했습니다. 에뮬레이션은 수학 함수와 호출 규약에 한정됩니다.

## 독립 CPU 벤치마크

후속 [게임 내 측정](verification/early/RESULTS.md)에서는 8바이트 독립 입력 1.71배, 의존 입력 4.04배를 기록했습니다. 테스트 세이브 로드 후에도 적용 상태를 확인했습니다. 전체 시작 시간 단축은 확인되지 않았습니다. 아래 표는 별도 실행 파일에서 얻은 초기 자료입니다.

Ryzen 7 9800X3D에서 원본 알고리즘을 C++로 재현한 순차 구현과 새 구현을 비교했습니다. 한 회차에 1,048,576개 키를 처리하고, 순서를 교대해 21회 측정한 뒤 중앙값을 구했습니다. [초기 측정](verification/cpu.txt) 후 [테스트용 어셈블리](tests/Relay.asm)로 SKSE 전달 단계의 두 점프를 모사해 다시 측정했습니다. 아래는 [분기 비용을 포함한 5회 실행](verification/cpu-relay.txt)의 배율 중앙값입니다. 다른 작업이 실행 중인 PC에서 측정해 편차가 있습니다.

| 입력 | 4바이트 | 8바이트 |
|---|---:|---:|
| 서로 독립적인 키 | 0.92배 | 2.01배 |
| 앞 해시에 의존하는 키 | 2.73배 | 3.93배 |

4바이트 독립 입력은 5회 모두 느려져 기본 적용에서 제외했습니다. 실제 SKSE 주소 배치와 게임의 키 분포는 다를 수 있습니다. 게임 전체의 FPS, 프레임 시간, 로딩 시간 개선 폭은 이 수치로 추정할 수 없습니다.

## 빌드 재현

Windows x64, MSVC 14.50, xmake 3.0.6, alandtse CommonLibSSE-NG v12.1.0 소스(`8ffc2b74af015f837de53cc02b0cb470a15678e4`)를 사용했습니다. Visual Studio 2026 x64 개발자 PowerShell에서 다음 명령을 실행합니다. [빌드 경로](startup/BuildRoot.ps1)는 `-BuildRoot`, 환경 변수 `SKYRIM_BUILD_ROOT`, 기존 `G:\skyrim-build` 순으로 선택합니다. 이때 지정하는 폴더는 프로젝트별 폴더의 상위 경로입니다. 네이티브 빌드와 계측 모듈은 `SkyrimStartup\native`, 레코드 조사 도구는 `SkyrimStartup\recordview144`에 저장합니다. 공용 경로가 없거나 `-LocalBuild`를 쓰면 종전의 프로젝트 내부 `build`를 사용합니다. 과거 검증용 도구에 기존 경로가 필요할 때도 이 옵션을 사용하세요. 기본 ZIP 출력은 `dist`이며 `-SkipPackage`로 빌드 검증만 할 수 있습니다. 외부 라이브러리 경로를 바꿀 때는 새 빌드 폴더를 사용하세요. [공용 경로 검증과 정리 내역](verification/cleanup/RESULTS.md)을 참고하세요.

```powershell
.\build.ps1 -CommonLibRoot 'D:\src\CommonLibSSE-NG' -Configure -Benchmark
```

`tests/verify_image.py`는 이미 분석 가능한 로컬 1.6.1170 이미지가 있을 때만 실행합니다. `pefile`이 필요하며, 에뮬레이션에는 `unicorn`도 필요합니다. `verification/verify_release.py`는 이 빌드에서 확인한 위치를 사용하므로 DLL 해시가 다르면 중단합니다.

```powershell
python tests/verify_image.py 'D:\analysis\SkyrimSE.exe' --emulate
# 보관한 원래 릴리스 바이너리의 위치를 지정합니다.
python verification/verify_release.py build/windows/x64/releasedbg/SkyrimFastCRC.dll
```
