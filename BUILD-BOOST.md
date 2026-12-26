# Skyrim Startup Boost – SKSE | RC 13 and previous test releases

Copyright 2026 servaltullius. Original ActiveStartupSuite code by the author is offered under the GNU General Public License, version 3 or any later version (SPDX GPL-3.0-or-later), without warranty. See [LICENSE](LICENSE). This grant covers the author's code for this integrated plugin, including its original build and integration code. Third-party code retains its original notices, licenses and exceptions. Research and benchmark data are not part of this grant.

## RC 13 Full · 1.2.3.12

RC 13 has a new core and a new setup helper. The core INI, the dependencies and the shared MO2 and USVFS files keep the RC 12 pins. A review of RC 12 after its release found three small faults. None of them changes what a mod computes. Core 1.2.3.12 and Setup 10 fix them.

- `SuiteCompass.cpp` writes `reason=loaded_first` to `CNO_DONE` if Compass Navigation Overhaul loaded before the core. The mod waits 6 seconds while it loads, so the core cannot remove a wait that is already over. The helper now says so and advises MO2. Before, it said that there was nothing to do.
- `RunResults.cs` treated a second thread in Modex, Wheeler or Photo Mode as an error and told the user to stop saving. The core only hands the rest of the work back to the mod in that case. The helper already knew this for the two boosts of Open Animation Replacer.
- `ModexCells.cpp` now stops the background index when it cannot place its hooks. With `early=1` the index kept running until the main menu.

`PG_RULE_RESULT` ended with a fixed `other=0`. It now has `passed`, the number of calls that went to Windows because another thread was inside.

Use `Boost-1.2.3.12-rc.13-Sources.zip` with the Test 6 dependencies and `cellz.lib`, and build it as the RC 12 section says. Check the result with `python -B tests/check_universal_exports.py --rc13 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc13`.

For Full, put the core archive, the sources and the Test 6 dependencies in BASE/fullRC13/release/publish, create BASE/fullRC13/installer and run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC13/installer`. The output is fullRC13/release/github.

## RC 12 Full · 1.2.3.11

RC 12 has a new core and a new setup helper. The core INI, the dependencies and the shared MO2 and USVFS files keep the RC 10 pins.

Core 1.2.3.11 runs the boosts for individual mods on all three game versions. Up to 1.2.3.9 the code left them off where nobody had compared the results. `MenuFaces.cpp`, `PgRules.cpp`, `LiveWalk.cpp`, `Images.cpp` and `RaceModelProbe.cpp` did not run on 1.5.97. `ModexCells.cpp`, `PluginFilterRuntime.h` and the startup icons of Photo Mode 3 ran only on 1.6.1170. The trials on 1.5.97 and 1.7.104 compared every result with `Audit=1`. A boost still turns itself off when it does not recognize the code of the mod, and `CompassWait` stays off on 1.7.104.

SKSE sends DataLoaded to the plugins in the order in which it loaded them, first the ones in the game folder and then the ones that MO2 adds. A mod in the game folder has finished its work before the core hears of it. `load` in `ActiveStartupSuite.cpp` therefore looks for the DLLs of six mods. If one of them is already there, `connectsEarly()` is true and their hooks go in at InputLoaded, as they always do on 1.5.97. The log shows it as `SUITE_ORDER early=1`. InputLoaded does not run on the thread that loads the data, so the first caller owns such a hook. `PgRules.cpp` lets all threads take turns instead, because PGLite calls it from worker threads first.

Two places needed addresses for 1.5.97. `RaceModelProbe.cpp` finds the constructor and the path resolver of the game by the Address Library numbers 69636 and 68484, and `RaceProbeSite.h` checks the call between them. `ImageSite.h` lists the resize function of Photo Mode 1.9.1, 2.0.2 and 2.0.3 for that game version.

The core also prepares the icons of Wheeler Refined 1.3.4. That build parses and draws an icon in two functions, so `Reader::wheel` in `startup/pixels/ImageSite.h` checks both of them and everything that the two NanoSVG calls reach. Refined writes a size into an icon whose `width` or `height` is missing or a percentage, and takes it from the `viewBox`. `withSize` in `startup/pixels/PreparedIcons.h` writes the same text, because an icon is found by the text that reaches the parser.

Use `Boost-1.2.3.11-rc.12-Sources.zip` with the Test 6 dependencies and `cellz.lib`. Call `startup/trace/build-msvc.ps1` with the switches that `startup/suite/build-test6.ps1` lists, `-Runtime170104` and `-ImageTestFiles`. The wrapper itself has no `-ImageTestFiles` parameter. Give `-ImageTestFiles` a supported `wheeler.dll` first, a `po3_PhotoMode.dll` second and any further DLLs of the two mods after them. Without this parameter the build still passes, but it does not check the code of those DLLs. `-PgTestImage` takes a supported `PGLite.dll`, and `tests/PgRules.cpp` runs only with it. `tests/RaceProbeSite.cpp` is compiled by hand, and its first lines name the arguments.

Check the result with `python -B tests/check_universal_exports.py --rc12 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc12`.

Setup 9 says why the common boost is not complete. If another plugin already replaced the game's file reads, the core leaves them alone and writes the name of that plugin to `ActiveStartupSuite.Loader.log`. `SetupPlan.cs` reads the name from there, and the result screen and the copied record show it.

Setup 9 also takes every public release of USVFS 0.5.7.2-pr99, alpha.1 to alpha.9, as an original. `startup/suite/options/originals.json` lists them with the archive that each one comes from. `package_full.py` compares them with the files in BASE/manager5/originals, so put the four USVFS files of each release there in a folder named after its key. The proxies and the DLLs may come from different releases, because Setup saves and restores each file by itself.

The RC 12 kit was packed from BASE/fullRC12/release/publish by the `package_full.py` of tag `v1.2.3.11-rc.12`.

## RC 11 Full · 1.2.3.9

RC 11 replaces only the setup helper. The SKSE package, its sources and the shared binaries keep the RC 10 pins, and so do the mod name and the restore records. Setup 8 accepts SKSE 2.2.6 next to 2.2.8 on game version 1.6.1170. `OLDER_SKSE` in `package_full.py` holds the hashes, and the loader and the DLL must come from the same release. Setup 8 also names the game version when it refuses `SkyrimSE.exe`.

With the RC 10 inputs in place, create BASE/fullRC11/installer and run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC11/installer`. The output is fullRC11/release/github. `qa_full.ps1` needs the two SKSE releases in GAMES/prev and GAMES/prev226.

## RC 10 Full · 1.2.3.9

RC 10 has a new core and a new setup helper. The core INI, the dependencies and the shared MO2 and USVFS files keep the RC 8 pins.

Core 1.2.3.9 runs the animation name search and the list sort of Open Animation Replacer on game version 1.5.97 as well. The search works with 2.3.6 and 3.1.5 to 3.2.1, the sort with 3.1.5 to 3.2.1. OAR can handle its data message there before the core does, and on another thread than the one that sends the input message. The core therefore attaches at `kInputLoaded` on 1.5.97, and the first thread that searches owns the scan. `startup/oar/NameScanGate.h` holds this decision and `tests/OarNameAttach.cpp` tests it with racing threads. The other two game versions attach as before.

The core also prevents the exit crash that Open Animation Replacer causes on 1.5.97. It does not check the build of that mod. The game launches covered 2.3.6, 3.0.2, 3.1.5, 3.1.6, 3.2.0 and 3.2.1. `startup/oar/OarExit.h` hooks three engine functions and checks their code first. `startup/oar/ExitGuard.h` acts only on calls that come from the mod's own code. It leaves out the last hook if another mod changed that function during play. The build runs `tests/OarExitGuard.cpp`, which drives these callbacks through real hooks in random orders.

Use `Boost-1.2.3.9-rc.10-Sources.zip` with the Test 6 dependencies and follow the Test 6 build with `-Runtime170104`. The ZIP holds everything that the build, the packager and the export check read. It leaves out the trial tools for the author's own load order. Check the result with `python -B tests/check_universal_exports.py --rc10 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc10`.

Setup 7 tells what it has checked before an install from what is left to the user, recognizes the boosted or retained ModOrganizer.exe after an icon change, and lists only mods that the core can accelerate on the game version. `originals.json` holds the program hash of the boosted ModOrganizer.exe.

For Full, put the core archive, the sources and the Test 6 dependencies in BASE/fullRC10/release/publish, create BASE/fullRC10/installer and run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC10/installer` from the tag `v1.2.3.9-rc.10`. The output is fullRC10/release/github. Setup refuses to work while MO2 or a game is open and allows one operation at a time, so run `qa_full.ps1` and the window tests one after another with both closed.

## RC 9 Full · 1.2.3.8

RC 9 replaces only the setup helper. The SKSE package, its sources and the shared binaries keep the RC 8 pins, and so do the mod name and the restore records. Setup 6 accepts a `ModOrganizer.exe` whose only change is its icon. `originals.json` lists the program hash for this check, which covers the signature, the number of sections, the build time, the entry point and every section except the resources. `Boost.ProgramHash` and `program_hash` in `build_options.py` compute the same value. `skse64_loader.exe` is checked by its version number when its hash is not the official one, because it only starts the game with SKSE. The game, the SKSE DLL, the Address Library and the USVFS files must still match exactly.

Build it from the tag `v1.2.3.8-rc.9` with `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC9/installer`. The output is fullRC9/release/github. `qa_full.ps1` also installs and restores a modpack layout with changed icons.

## RC 8 · 1.2.3.8

Use `Boost-1.2.3.8-rc.8-Sources.zip` with the Test 6 dependencies and follow the Test 6 build with `-Runtime170104`. The build runs the native tests before it links the DLL. `tests/Universal.cpp` checks every order of the seven menu font requests. Check the result with `python -B tests/check_universal_exports.py --rc8 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc8`. The packager accepts only the tested DLL and INI.

For Full, put the core archive, the sources and the Test 6 dependencies in BASE/fullRC8/release/publish, create BASE/fullRC8/installer and run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC8/installer`. The output is fullRC8/release/github. Setup 5 is Setup 4 with the new core pins. The installer sources ship in Docs/Manager. The RC 7 section covers the compiler and the helper tests.

## RC 7 Full · 1.2.3.6

RC 7 replaces only the setup helper. The SKSE package, its sources and the shared binaries keep the RC 4 pins. Setup 4 is a WPF window compiled with the .NET Framework 4 `csc.exe`, so the C# sources must stay within C# 5. `SetupWindow.xaml` and `Setup.ico` are embedded in the EXE.

Run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC7/installer` with the same inputs as RC 6. Add `--compile-only` to build the EXE without the ZIP, or `--package-only` to pack an EXE that is already built. Every compile gives the EXE a new hash. The output is fullRC7/release/github. `tests/SetupResults.cs` checks how launch records are read, see RC 6 for how to compile it. `startup/suite/options/qa_full.ps1` installs and restores on synthetic MO2 folders and needs an STA PowerShell. `tests/SetupSelection.cs` drives the real window through choices, installs and undos. Its header says how to compile it. Give it a copy of the `ae` folder that qa_full.ps1 leaves behind. Run the Setup tests one after another, because Setup allows one running operation at a time.

## RC 6 Full · 1.2.3.6

RC 6 ships Setup 3. RC 4 and RC 5 installations do not require another install. The SKSE package, its sources and the shared binaries have the same pins as RC 4. Keep the RC 4 mod name and restore records. The installer sources ship in Docs/Manager and in this tag under startup/suite/options.

From the repository root on Windows with .NET Framework 4.8, run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC6/installer` against the verified release inputs. BASE is the external build root. The packager reads the original and candidate MO2 and USVFS files, the RC 4 artifacts under fullRC4/release/publish and the previous archives under release7/publish. It checks their hashes before writing fullRC6/release/github. Use the corresponding tag for historical Full builds. To test the helper, compile tests/SetupResults.cs with Framework64 csc, /codepage:65001 and a reference to the generated setup executable. Run the test executable beside the helper with a new empty-directory path that does not yet exist.

## RC 4 · 1.2.3.6

Use the RC 4 sources and the same dependencies and switches as RC 3. Verify the DLL with `tests/check_universal_exports.py --rc4` and build the MO2 archive with `startup.suite.package_nexus --rc4`. The Full installer sources and pinned inputs are in Docs/Manager. Use its package_full.py with fullRC4 as the output directory under the build root. No third-party game or mod files are included.

## RC 3 · 1.2.3.5

Use the matching RC 3 source and Test 6 dependencies. Follow the Test 6 procedure with `-Runtime170104` and check `python -B tests/check_universal_exports.py --rc3 <DLL>`. The menu event recorder is a separate test fixture and is excluded from the package. The pinned core packager uses `--rc3`. See [the core guide](startup/suite/docs/RC3.md) and [Full setup](startup/suite/options/Full.md).

## RC 2 · 1.2.3.4

Use `Boost-1.2.3.4-rc.2-Sources.zip` with the Test 6 dependencies. Follow the Test 6 build below and add `-Runtime170104` to the last command. This builds version 1.2.3.4 with the Test 7 INI. Check it with `python -B tests/check_universal_exports.py --rc2 <DLL>`. Packaging with `python -B -m startup.suite.package_nexus <DLL-directory> --rc2` requires the tested DLL and INI hashes.

See the [installation and update guide](startup/suite/docs/RC2.md). Run `python -B -m startup.suite.harness.compat after.log --previous before.log` from the source root. To compare common loader activity, add `--loader after-loader.log --previous-loader before-loader.log` with the corresponding ActiveStartupSuite.Loader.log files. Compare only logs from the same profile and matching runs. The optional SUITE_TEXT rows describe short ASCII conversions. Check the original SUITE_COMPAT rows for cell and image acceleration. The native tests compare both conversion directions with Windows, including invalid inputs, deactivation after a mismatch and concurrent calls. See the Windows APIs for [widening](https://learn.microsoft.com/en-us/windows/win32/api/stringapiset/nf-stringapiset-multibytetowidechar) and [narrowing](https://learn.microsoft.com/en-us/windows/win32/api/stringapiset/nf-stringapiset-widechartomultibyte).

## RC 1 · 1.2.3.3

Extract `Boost-1.2.3.3-rc.1-Sources.zip` and the Test 6 dependencies as described below. Use the Test 6 commands with `-Runtime170104` on the final command. The RC 1 source revision builds 1.2.3.3. Use the original Test 7 tag to reproduce 1.2.3.2. This candidate has no personal launcher or experimental loader window.

Check a local build with `python -B tests/check_universal_exports.py --rc1 <DLL>`. The packaging command `python -B -m startup.suite.package_nexus <DLL-directory> --rc1` requires the exact tested DLL and INI. A separate rebuild can differ in hash. See the [install guide and version limits](startup/suite/docs/RC1.md). With the source root as the current directory, compare two complete logs using `python -B -m startup.suite.harness.compat after.log --previous before.log`.

## Test 7 · 1.2.3.2

Use the original 1.2.3.2 Test 7 sources and Test 6 dependency archive. Start with a fresh source directory, a fresh extraction of the dependencies there and a new build directory. Repeat this after any interrupted build. An existing `.local/test6/cmake-out` directory stops the wrapper even if the build output path is new. Follow the Test 6 steps below. Add `-Runtime170104` to the `build-test6.ps1` invocation. This selects the three Steam runtimes, the SE Compass exit guard and the Test 7 INI header. Omitting the switch selects the two-runtime build. The pinned CommonLib source implements Address Library V5.

Use only the matching source revision for each historical release. Without the switch the RC source still uses the older two-runtime development version number. That build is ineligible for release. The packager checks the exact DLL and INI hashes.

Run `python -B tests/check_universal_exports.py --runtime7 <Test7-DLL> <Test6-DLL>`. Use `python -B -m startup.suite.package_nexus <Test7-DLL-directory> --test7` to package the verified pair. See [installation and limitations](startup/suite/docs/Test7.md).

For the full set, download Boost-Full-Test5.zip, Boost-USVFS-Test5.zip and Boost-MO2-Test5.zip from [Test 5](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.1.14-test.5) into one directory. Run `python -B -m startup.suite.options.package_test7 <Test7-DLL-directory> <Test5-downloads> <output-directory>`. This verifies the pinned pair and all three published archives. Full embeds the identical SKSE ZIP and retains the TEST 05 manager with its original sources, licenses and pins. The single-option archives omit the SKSE ZIP. Rerun after an interrupted write. If a different archive already exists, select a fresh output directory. The two option source archives and the Test 6 dependency ZIP are unchanged and included as separate Test 7 release assets. See [options and restore](startup/suite/options/Options7.md).

### Public CI

The [Windows workflow](.github/workflows/ci.yml) builds the plugin from a clean source archive. It checks the published Test 7 DLL against the release hash and verifies the new build's exports, INI and supported runtimes separately. It does not publish the build or launch the game.

[Fixture preparation](tests/prepare_public_ci.py) verifies three MO2 2.5.2 source files and compiles the Windows directory tests. The [test runner](tests/run_public_ci.py) requires the four directory tests, MO2 refresh, notices, licenses, the Test 7 DLL and the Phase 1 README measurements to pass.

The [Phase 1 summary](verification/suitePhase1/readme-summary.json) contains only the published [trial measurements](verification/suitePhase1/RESULTS.md#4-실게임-abba) and the timeout note excerpt. CI checks the matching sections in the [package README](startup/suite/docs/README.md) and [project README](README.md). Local runs also check the original summary when available. The two historical tests that require the 1.1.0 DLL and Beta 2 ZIP remain local.

## Test 6 · 1.2.3.1

Use the public source archive of tag `v1.2.3.1-test.6` and `Boost-Dependencies-1.2.3.1.zip` from the matching [release](https://github.com/servaltullius/Skyrim-Startup-Boost/releases). Extract the dependency archive into the source root, preserving `.local`. The dependency ZIP SHA-256 is `19b4c857ad3edfb7685a91a6872fce144eed72f36e4671a5d745fc6f95e74605`. Never install the dependency ZIP in MO2.

Use a fresh short local path and the same VS 2026 x64, PowerShell 7, xmake 3, Python 3.13 and Windows SDK environment described below. Unset COMMONLIB_PREBUILT and COMMONLIBSSE_ROOT. Run these commands from the source root in an x64 developer PowerShell.

```powershell
$root = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
$base = New-Item -ItemType Directory -Path (Join-Path $root.FullName 'prereq')
$test = New-Item -ItemType Directory -Path (Join-Path $root.FullName 'test6')
./build.ps1 -BuildRoot $base.FullName -Configure -SkipPackage
$lib = Join-Path $base.FullName 'SkyrimStartup/native/windows/x64/releasedbg'
./startup/suite/build-test6.ps1 -BuildRoot $test.FullName -PrebuiltLibDir $lib
```

[The wrapper](startup/suite/build-test6.ps1) builds cellz.lib from the inflate subset of zlib 1.3.1 with the dynamic MSVC runtime before running the integrated tests and building the DLL. It expects a fresh .local/test6 directory. The dependency archive extends the Test 1 dependencies with those zlib sources and two NanoSVG headers from Wheeler snapshot d4f55ddcf4f39a1b3876e46770230bdb16a6ab23 with CRLF line endings. Their notices are [included](startup/suite/docs/licenses/Test6-images-and-zlib.txt).

Use the resulting DLL and INI together. Only the [measured pair](verification/suitePhase3/full1231.json) can be packaged with `python -B -m startup.suite.package_nexus <pair-directory> --test6`. Different compiler and linker output requires separate verification. The package contains the SKSE mod alone. No external manager build or modified upstream DLL is needed.

## Previous releases · corresponding source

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

## Development build · integrated RaceSwapper check

From this checkout, use the build library prepared above and a fresh output folder outside the source tree. This is the 1.2.2.0 experiment with both the model check and archive prefetch.

```powershell
$trial = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
./startup/trace/build-msvc.ps1 -ActiveStartupSuite -TestStartupSuite -NexusTrial -Universal -RaceProbeTrial -ArchiveTrial -BuildRoot $trial.FullName -PrebuiltLibDir $lib
```

Keep the generated ActiveStartupSuite.dll and ActiveStartupSuite.ini together. The DLL contains the model check. No separately patched RaceSwapper DLL or private symbols are required. On Steam 1.6.1170, the check requires both PGLite and RaceSwapper and a single recognizable existence test. Unsupported patterns keep the original file access. The check stays inactive on 1.5.97. The 1.2.3.8 core also recognizes RDF 1.5.1, 1.5.6 and 1.6.0, and runs on 1.7.104 with RDF 1.6.0. In an isolated profile set Audit=1 in [RaceModelProbe] to compare the original file opens, then Audit=0 to measure acceleration. See the [later measurements](verification/suitePhase3/full1231.json). Public Test 5 package pins remain unchanged.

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
