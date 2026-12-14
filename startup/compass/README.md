# Compass Navigation Overhaul 2.2.0 초기 대기 제거 시험판

**[실측 기록과 한계](../../verification/compass/RESULTS.md)** · [설치본과 시험판 해시](../../verification/compass/package.json)

원작자는 alexsylex다. [공개 소스의 2.2.0 변경 시점](https://github.com/alexsylex/CompassNavigationOverhaul/blob/2008c4666057e86bc825d8f29166776f0039bf2e/source/main.cpp#L9-L23)을 기준으로 초기화 도중의 `std::this_thread::sleep_for(6s)` 한 문장을 제거했다. 같은 대기를 다루는 [기존 Sleep Fix](https://www.nexusmods.com/skyrimspecialedition/mods/194643)도 있다. 이번 파일은 이 PC에서 원작자 소스로 직접 빌드한 별도 시험판이다.

## 사용 범위와 해제

- 시험한 원본은 [Compass Navigation Overhaul](https://www.nexusmods.com/skyrimspecialedition/mods/74484) 2.2.0.0이며 DLL SHA-256은 `4449723B381FA111FA8F21BFDE4E899DCE53001308F0CC1920C55033BF0F51BA`다. Skyrim SE 1.6.1170과 이 모드팩에서만 시험했다. 원본 DLL의 정확한 빌드 커밋은 확인할 수 없었다. 버전과 DLL 작성 시각, 배포 이후의 소스 변경 이력을 기준으로 커밋을 선정했다. 컴파일러와 빌드 결과는 원본과 차이가 있다.
- 기존 모드와 Infinity UI 등 선행 모드 및 사용 중인 UI 패치를 유지한다. ZIP은 원본의 `SKSE/Plugins/CompassNavigationOverhaul.dll`만 가리며 안내문과 라이선스를 포함한다. 원래 INI, SWF 등 나머지 파일이 필요하다.
- 적용할 경우 MO2에서 별도 모드로 설치하고 원본보다 높은 파일 우선순위를 준다. 같은 DLL을 바꾸는 다른 수정판과 중복 적용하지 않는다. 프로필의 최종 제공자가 이 시험판인지 확인한다. 원본 DLL을 직접 덮어쓰지 않는다.
- 게임 완전 종료 후 이 시험판만 비활성화하면 기존 모드가 다시 DLL을 제공한다. 원본 업데이트 시에도 먼저 해제한다. 검증하지 않은 게임 버전, VR 및 다른 나침반 포크에 적용하는 것은 권장하지 않는다.

## 재빌드 및 로그 분석

Windows x64 개발자 PowerShell, MSVC, CMake, Ninja, Git, vcpkg, Python 3.10 이상을 사용한다. 원작자 저장소와 CommonLib 저장소는 지정 커밋을 포함해야 한다. [준비 코드](prepare.py)는 작업 사본으로 소스를 추출하고 원작자 CMake의 게임 폴더 자동 복사 단계를 제외한다. [빌드 명령](build.ps1)은 새 작업 사본을 위한 것으로 기존 빌드가 있으면 중단한다.

```powershell
git clone --no-checkout https://github.com/alexsylex/CompassNavigationOverhaul.git .local/cno-source
git clone --no-checkout https://github.com/alandtse/CommonLibVR.git .local/cno-common
.\startup\compass\build.ps1 -CommonLibRepo .local/cno-common -VcpkgRoot "$HOME\vcpkg"
```

2.2.0 당시 [의존성 정의](https://github.com/alexsylex/CompassNavigationOverhaul/blob/2008c4666057e86bc825d8f29166776f0039bf2e/cmake/ports/commonlibsse-ng/portfile.cmake)에 있는 CommonLibVR과 OpenVR 리비전, 원작자 프로젝트의 vcpkg 기준 버전을 사용한다. OpenVR 헤더와 고지문은 Git blob 해시로 대조한다. 원래 다중 런타임 플래그와 Xbyak을 유지했다. 이 PC에서는 이미 있던 CommonLib 저장소의 같은 커밋을 사용했다. 빌드 경로와 시간 등에 따라 재빌드한 DLL 해시는 달라진다.

[분석기](timing.py)는 보존된 게임 로그와 DevBench 세션만 읽는다. 동일 프로필, SKSE 플러그인 이름·버전, INI와 주요 DLL 해시, 시작 순서 및 메뉴 검증을 점검한다. 이번 시험 폴더를 보유한 환경에서 아래와 같이 재현한다.

```powershell
$t = '.local/compassTrial'
python -X utf8 startup/compass/timing.py "$t/original1" "$t/tested1" "$t/tested2" "$t/original2" --out verification/compass/comparison.json
python -X utf8 -m unittest discover -s tests -p "test_*.py"
```

[패키지 생성기](pack.py)는 빌드한 DLL의 해시와 실제 세이브 및 HUD 로드 기록을 확인한다. 기존 압축파일은 덮어쓰지 않는다. 수집한 개인 로그는 패키지에 넣지 않는다.
