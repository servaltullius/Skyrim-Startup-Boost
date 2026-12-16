# Skyrim Startup Boost – SKSE | Test 4 and legacy Test 1

Copyright 2026 servaltullius. Original ActiveStartupSuite code by the author is offered under the GNU General Public License, version 3 or any later version (SPDX GPL-3.0-or-later), without warranty. See [LICENSE](LICENSE). This grant covers the author's code for this integrated plugin, including its original build and integration code. Third-party code retains its original notices, licenses and exceptions. Research and benchmark data are not part of this grant.

## Corresponding source

For **Test 4 (1.2.1.14)** use **Boost-1.2.1.14-Sources.zip** plus the dependency archive below. Follow the Test 4 section after preparing the build library. GitHub’s automatic tag archives refer to the original Test 1.

For **Test 1 only**, get **Source code (zip)** for the tag and **Boost-Dependencies-1.2.1.10.zip** from [the same release](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.1.10-test.1). Extract the dependency ZIP into the directory containing this file. Preserve the hidden `.local` directory. Neither archive is for installation in MO2.

- `lib/commonlibsse-ng` contains CommonLibSSE-NG v12.1.0 at 8ffc2b74af015f837de53cc02b0cb470a15678e4. The license, exceptions and attribution are included. The build generates a changed Trampoline.cpp with [prepare-optional.ps1](startup/combo/prepare-optional.ps1). See the notices inside the MO2 ZIP.
- `lib/minhook-1.3.4` and `lib/spdlog-1.16.0` contain source and licenses. The xmake build uses the pinned packages, with compiled spdlog, std_format and wchar enabled. Skyrim VR is disabled. DirectXMath 2024.02 and DirectXTK 24.2.0 are fetched by xmake.
- `.local/audit8` contains the exact MIT inputs used from [FasterSaveAndStartupLoading](https://github.com/theosw/FasterSaveAndStartupLoading/tree/ea3437b8a99acb39129d6c5b231f341d8e692618) and [AsyncShaderStartup](https://github.com/theosw/AsyncShaderStartup/tree/c78fc8a330ae57151c9b6b77999f63d71e4e093e). [nexus_sources.py](startup/suite/nexus_sources.py) checks their fingerprints and generates the integrated adapters without modifying upstream files.

## Build

Use Windows x64, PowerShell 7, Visual Studio 2026 MSVC 14.50 x64 developer environment with Windows SDK, xmake 3 and Python 3.13. Use a clean, short source path. Unset COMMONLIB_PREBUILT. Run from the source root. The initial build prepares the native library. Do not install the unrelated CRC target.

```powershell
$build = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
./build.ps1 -BuildRoot $build.FullName -Configure -SkipPackage
$lib = Join-Path $build.FullName 'SkyrimStartup/native/windows/x64/releasedbg'
./startup/trace/build-msvc.ps1 -ActiveStartupSuite -TestStartupSuite -NexusTrial -SceneRegistryTrial -BuildRoot $build.FullName -PrebuiltLibDir $lib
```

Pair ActiveStartupSuite.dll with [NexusTrial.ini](startup/suite/NexusTrial.ini) renamed ActiveStartupSuite.ini. SceneRegistry is compiled but off in this configuration. No external MO2 tools or replacement files are needed. The package command `python -B -m startup.suite.package_nexus <pair-directory> --boost` accepts only the exact game-tested hashes. A new build needs separate verification. The build recipe does not promise byte-identical recompilation.

The public history masks one local test slot name. Historical commit identifiers in benchmark records refer to the development repository. Local saves, crash dumps, logs, PDBs and personal builds are not distributed.

## Test 4 · one SKSE plugin for Steam 1.5.97 and 1.6.1170

Use the universal checkout (Boost-1.2.1.14-Sources.zip) with the same dependency archive. The Test 1 tag alone lacks these changes. Use a clean output directory with the dependency library in $lib from above.

```powershell
$dual = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
./startup/trace/build-msvc.ps1 -ActiveStartupSuite -TestStartupSuite -NexusTrial -Universal -BuildRoot $dual.FullName -PrebuiltLibDir $lib
$out = Join-Path $dual.FullName 'SkyrimStartup/native/windows/x64/releasedbg'
python -B tests/check_universal_exports.py "$out/ActiveStartupSuite.dll" "<AE Test 1 directory>/ActiveStartupSuite.dll"
python -B -m startup.suite.package_nexus $out --universal
python -B -m startup.suite.options.package_universal "<Boost-Full-Test1.zip>" "<universal MO2 ZIP>"
```

The Universal build has one runtime-checked entry point and the same 19 configured modules on both runtimes. The private SceneRegistry experiment is outside that set and is not compiled. The archive manifest lists runtime and SKSE versions in corresponding order. Only pinned inputs are accepted. Rebuilds can have different digests and require verification before repinning. Full reuses the existing manager and its embedded third-party binaries unchanged. See the [universal guide](startup/suite/docs/Universal.md).
