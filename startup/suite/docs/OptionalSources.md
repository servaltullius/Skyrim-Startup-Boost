# Optional MO2 root files · sources and notices

These experimental replacements are based on Mod Organizer 2.5.2 and USVFS 0.5.7.2-pr99-alpha.9. The MO2 fork replaces 1 ms polling for refresh-worker slots with completion notifications and records aggregate refresh timings. It also puts a lock around every use of the shared `QSettings` object of `ModOrganizer.ini`. Without the lock, several threads use the object at the same time, and MO2 can crash while it starts a program. The official MO2 2.5.2 has the same problem. USVFS 2P.1 changes enumeration and container growth and retains the failure recovery and path handling fixes in the included patch. The changes to USVFS and to the refresh were prepared on 2026-12-16, the lock on 2026-12-31. The respective upstream copyright and license notices apply. Both programs are distributed under the GNU GPL, version 3 or later, with the additional notices and terms in their own license files.

| Replacement | SHA-256 |
|---|---|
| ModOrganizer.exe | `2bec3556e6def644ade6d5c7ab5db031efad8cb1d72b16d388489a2d912d2c52` |
| usvfs_x64.dll | `36abf51b12bf2bd276e966d599d9a5b3d16c2e7ba626ddda6de43fbce101505d` |
| usvfs_x86.dll | `da28554259d3272dd1f9fe3e05c52171f6c717098a73d0c4aca987a1eb5049ac` |
| usvfs_proxy_x64.exe | `6b3dda883466dd0ffa66fb87d277afc903dd769ccfe62b89ab5da17fc701b3ad` |
| usvfs_proxy_x86.exe | `8acdfbbeaca7e28a737c812572cdb2310d071b43cf9ea2d9de5078f427225bd6` |

## USVFS 2P.1

`source/src` is the modified tree. `source/optional.patch` applies to revision `5f803d57295c6e485ca094e225b4bc03ab18d48a`. The archive includes the build script, both vcpkg triplets, the upstream license, upstream bundled notices, and the x86/x64 dependency notices. The dependency directory gives exact upstream archives, vcpkg recipes and patch provenance extracted from the installed packages' SBOMs. [USVFS alpha.9](https://github.com/Illustar0/usvfs/tree/5f803d57295c6e485ca094e225b4bc03ab18d48a)

Run the source build from PowerShell 7 with a clean output root, Ninja, CMake, and Visual Studio 2022 v143 14.44. The previous build used compiler 14.44.35207. Use the shipped vcpkg ports as overlays with `VCPKG_OVERLAY_PORTS`, and load the exact upstream archives into the vcpkg downloads cache selected by `VCPKG_DOWNLOADS`. The status files record the installed versions and ABI IDs. vcpkg build tooling is available upstream. [vcpkg](https://github.com/microsoft/vcpkg)

```powershell
pwsh -NoProfile -File source/build.ps1 -Root C:/build/usvfs-2p1 -Vcpkg C:/tools/vcpkg
```

## MO2 refresh replacement

The `upstream/` directory contains the source components used from the published MO2 2.5.2 superproject snapshot at release commit `9c130cb`. The six changed source files are in `changes/`. The included `startup.mo2native.settings_lock` module also generates them, with the refresh changes of `startup.mo2native.refresh` in `--always` mode. Three files hold the refresh changes (`envfs.h`, `envfs.cpp`, `directoryrefresher.cpp`) and three hold the lock (`settings.cpp`, `settingsutilities.h`, `settingsutilities.cpp`). The compiled internal libraries githubpp, esptk and bsatk are under `upstream/`. [Mod Organizer 2.5.2](https://github.com/ModOrganizer2/modorganizer/releases/tag/v2.5.2)

Build from the included `build/` directory with MSVC v143 14.44, CMake, Ninja and Qt 6.7.1 MSVC 2019 x64. Regenerate the named import libraries in a private directory from the included `.def` files with `lib.exe /machine:x64 /def:<name>.def /out:<name>.lib`. The build links the installation's uibase, archive and USVFS interfaces. The supplied `build/usvfs` headers match the launcher build inputs. The build requires the Boost 1.85.0 headers and MSVC 14.3 libraries, libbsarch 0.0.12, LZ4 1.9.4, DirectXTex headers and zlib 1.3.1. Place Boost, libbsarch and LZ4 under a directory matching the `DEPS` layout in the included CMakeLists. Prebuilt Boost and LZ4 inputs are available from the MO2 build project. [MO2 build dependencies](https://github.com/ModOrganizer2/mob/releases/tag/2.5-dependencies) · [Qt 6.7.1](https://download.qt.io/online/qtsdkrepository/windows_x86/desktop/qt6_671/) · [libbsarch 0.0.12](https://github.com/ModOrganizer2/libbsarch/releases/tag/0.0.12)

```powershell
python -B -m startup.mo2native.settings_lock <super>/modorganizer/src <work>/src
cmake -S startup/mo2native -B <work>/build -G Ninja -DCMAKE_BUILD_TYPE=RelWithDebInfo -DBUILD_LABEL=9c130cb-refresh-lock -DSUPER=<super> -DDEPS=<deps> -DIMPORTS=<imports> -DUSVFS=<absolute-build-usvfs-directory> -DDDS_ROOT=<dds> -DZROOT=<zlib> -DCMAKE_PREFIX_PATH=<qt> -DORGANIZER_SOURCE=<work>/src
cmake --build <work>/build --target organizer
```

The Qt entry point helper in this build offers BSD-3-Clause terms. Qt runtime DLLs retain their original terms and are obtained from MO2 and Qt. libbsarch_OOP is built from the included libbsarch source. The Delphi `libbsarch.dll` is taken from the matching MO2 dependency as an external dynamic runtime. The launcher also uses the Microsoft Visual C++ x64 runtime including `msvcp140_atomic_wait.dll`. [Qt Base 6.7.1](https://github.com/qt/qtbase/tree/v6.7.1) · [Microsoft Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe)
