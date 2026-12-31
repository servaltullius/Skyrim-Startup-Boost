# Skyrim Startup Boost – SKSE | RC 18 and previous test releases

Copyright 2026 servaltullius. Original ActiveStartupSuite code by the author is offered under the GNU General Public License, version 3 or any later version (SPDX GPL-3.0-or-later), without warranty. See [LICENSE](LICENSE). This grant covers the author's code for this integrated plugin, including its original build and integration code. Third-party code retains its original notices, licenses and exceptions. Research and benchmark data are not part of this grant.

## Public CI

The [Windows workflow](.github/workflows/ci.yml) runs for each push to `main` and to `codex/mod-update-compat`, for pull requests and by hand. It builds the core from a clean source archive and runs the native tests of the build. Then it checks the new DLL and the published DLL with `check_universal_exports.py`. It publishes nothing and does not launch the game.

[public_release.py](tests/public_release.py) downloads the dependencies and the published core. It reads their names and hashes from the pins in `startup/suite/options/package_full.py`, so the workflow needs no edit for a new version. A new version is pushed before its release is public. If a file is not in the release of this version yet, the script looks for it in the older releases and tries again for ten minutes. The workflow asks for the core only after the build. If a release comes later than that, run the workflow again by hand.

[Fixture preparation](tests/prepare_public_ci.py) verifies three MO2 2.5.2 source files and compiles the Windows directory tests. The [test runner](tests/run_public_ci.py) runs every Python test. Its list `LOCAL` names the classes and tests that need files that are not public. If any other test skips itself, or a test from `REQUIRED` is gone, the run fails. The runner also compares the published DLL with its pinned hash, and the exports and the INI of the new build with the published ones.

The workflow does not build the setup helper. The helper needs MO2 and USVFS files that are not part of the release.

The [Phase 1 summary](verification/suitePhase1/readme-summary.json) contains only the published [trial measurements](verification/suitePhase1/RESULTS.md#4-실게임-abba) and the timeout note excerpt. CI checks the matching sections in the [package README](startup/suite/docs/README.md) and [project README](README.md). Local runs also check the original summary when available.
## RC 18 Full · 1.2.4.0

RC 18 has a new `ModOrganizer.exe` and a new setup helper. The SKSE package, its sources, the dependencies and the four USVFS files keep the RC 17 pins, and so do the mod name and the restore record.

In MO2 2.5.2 several threads share the `QSettings` object of `ModOrganizer.ini`. Qt allows that only with a lock. Without one, a thread can read a wrong value, or MO2 closes with `0xc0000374` while it starts the game. `startup/mo2native/settings_lock.py` adds 21 lines to `settings.cpp`, `settingsutilities.h` and `settingsutilities.cpp`, which put a lock around every use of the object. The [results](verification/suitePhase3/RESULTS.md#배포판-mo2에-충돌-고침을-넣은-후보) list the trials.

Build this MO2 with `startup/mo2native/build-refresh.ps1 -Lock`, as [OptionalSources.md](startup/suite/docs/OptionalSources.md) says. `MO2-Refresh-Sources-A6FFB9E9E9.zip` has the sources, and `python -B -X utf8 -m startup.suite.optional_sources build MO2` packs them. A program that you build has another hash, and the helper accepts only the released one.

- `originals.json` has the hash of the new `ModOrganizer.exe` under `boosted` and the one of all earlier releases under `earlier`. Next to each stands the hash of the program without its resources, because users may put their own icon on the file.
- Setup 15 offers an update if it finds the earlier file, the four USVFS files and an intact backup of the original. It replaces only `ModOrganizer.exe`. If the installed core is not the one of RC 17, the same step replaces the core too. If any part fails, Setup puts everything back.
- Up to Setup 14 that second hash left out most of the file header, so an original with a damaged header passed as one with a new icon. Setup 15 also covers the header fields that Windows needs to start the program, and it refuses a file whose sections do not fit together.
- Setup replaces only the file that it has just checked, and it deletes only its own files. Any other file that turns up in the place of `ModOrganizer.exe` stays there or goes to the backup folder.
- Undo goes from either release straight to the original file. Setup 14 and earlier do not know the new file. They leave it alone and can still undo their own core.

With the RC 17 files in BASE/fullRC17/release/publish and the MO2 and USVFS source archives in BASE/boost/options/sources, create BASE/fullRC18/installer and run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC18/installer`. The output is fullRC18/release/github. `qa_full.ps1` and `qa_upgrade.ps1` test the helper on synthetic copies of MO2. `qa_full.ps1` needs the `ModOrganizer.exe` of an earlier release as `-Earlier`.

## RC 17 Full · 1.2.4.0

RC 17 has a new core and a new setup helper. The version follows 1.2.3.15 because SKSE keeps only four bits for the last number. The dependencies, the core INI and the shared MO2 and USVFS files keep the RC 16 pins. There is no new INI section and no new `SUITE_COMPAT` row. The [results](verification/suitePhase3/RESULTS.md#본체-1240--data-폴더의-목록-나눠-쓰기) list the trials.

Many SKSE plugins look through all names in `Data` for INI files of their own, and the game does it three times. With 7,393 names each search takes about 0.2 seconds in the USVFS of the Full release. The original one of MO2 2.5.2 takes about 0.1 ms for each name. `[MissingFiles]` now reads the folder once for each of the two kinds of search and hands these rows to every one of them.

- `startup/missing/DataList.h` holds the rows. A thread reads them while SKSE loads the plugins, once the way `std::filesystem` asks and once the way the game asks. Nothing is stored on the disk.
- `startup/missing/Install.h` replaces `FindFirstFileExW`, `FindNextFileW` and `FindClose` in the import table of each SKSE plugin that has all three, and `FindFirstFileA`, `FindNextFileA` and `FindClose` in the one of the game. Windows also goes on with a search in the other kind of text, so a plugin that imports `FindNextFileA` too gets that one replaced as well. If it is called for such a search, the core opens a search of Windows, moves it to the same row and leaves the rest to it. `LdrRegisterDllNotification` reports a plugin after Windows filled its table and before its code runs (`startup/suite/PluginNotice.h`, which `[AddressLists]` uses too). The game's table changes at `kInputLoaded`, after `[LiveWalk]` gave it back. CRDW and Open Animation Replacer keep their own searches, because `[LiveWalk]` and `[OarProjects]` take those over and accept only the functions of Windows there.
- Only a search for `Data\*` with the arguments of `std::filesystem` or of `FindFirstFileA` gets the rows. All other searches go to Windows, also those with a mask such as `*.ini`.
- `startup/missing/Changes.h` asks Windows to report changes in `Data`, `overwrite`, the folder of the game and, with MO2, the folder with all mods. For the rows it reports names, attributes, sizes, and the times of the last write and of the creation, whatever program makes the change. `Changes::update` takes these reports before each search.
- With MO2 the core finds the folder with all mods from the place of its own DLL. If the DLL is not in a mod, or Windows does not report changes there, the rows are not used and the log says `shared=0`.
- A plugin that asks before the first reading is done waits for it, but only while new rows come in. After 0.1 seconds without one it asks Windows itself. The thread cannot run while Windows loads another plugin, and the USVFS of MO2 2.5.2 can make it sleep. The lock of that USVFS (`RecursiveBenaphore`) can lose the signal for a waiting thread, which then goes on after four waits of 0.2 seconds. The log of the USVFS has `never released the mutex` in these cases. In `se640` KID waited 0.63 seconds for the thread that way.
- When a name in `Data` appears or goes away, the thread reads the folder again once nothing has changed for 0.1 seconds. Until it is done, Windows answers. The pause is there for other programs in the same MO2. Windows reports what they do before their USVFS shows it, and without the pause the thread could keep the rows from before the change. After 32 readings, two for each change, Windows answers for good.
- When only the contents, times or attributes of a file changed, the core asks Windows about this name before the next search. It may be a file of a mod that is switched off or loses to another mod. po3_LockVariations also opens five INI files for writing and changes nothing. `GetFileAttributesExW` comes first. If it does not agree with the row, a search for the name decides, because with MO2 such a search takes 3 to 5 milliseconds. If the search differs too, the row gets the new values in both lists, and the folder is not read again. The core asks again before each later search until 0.1 seconds have passed since the last report.
- The folder is read again after all if the name has letters outside ASCII, if the file is a link to another place, or if the thread is still reading one of the lists.
- The row `..` has the time of the folder of the game, which changes in every start of the large profile. It is renewed in the same way.
- The row `.` has the time of `Data`. In the USVFS the list shows the time of the real folder, and `GetFileAttributesExW` shows the one of `overwrite` after a file was made there. So here the thread reads the folder again when Windows reports `Data` itself. That also covers another folder that gets the name `Data`.
- One search in eight makes the thread read the folder again and compare it with the rows. `Audit=1` in `[MissingFiles]` compares every row of every search and passes on what Windows said. After the first difference Windows answers everything.
- The comparison covers the times of folders. It leaves out only the time of the last access, because Windows does not report it reliably.
- At the menu everything is handed back. A search that is still going on then keeps its rows and the functions that know its handle. When the last one is closed, the original functions return to the import tables.

These cases are left. The first two leave an old row until a comparison finds it.

- A file has two names in the same folder through a hard link, and a program writes through one of them. Windows reports only that name. In a random test this was 10 of 5,400 rows.
- A program under MO2 moves a file onto itself. The USVFS drops the name from its list and nothing changes on the disk.
- A plugin passes the handle of its search to another DLL that closes or continues it, or it does so itself through an address from `GetProcAddress`. Windows would then get a handle that it does not know, and the call can hang or crash. The core answers only calls with the arguments of `std::filesystem`, which keeps the handle to itself, so this is unlikely. It was not checked plugin by plugin.
- The thread makes the lost signal in the lock of the USVFS more frequent with MO2 2.5.2. It showed in 10 of 24 small trials with this core and in 4 of 20 with earlier ones. The thread that loses it is held up for 0.8 seconds and then goes on without the lock. The cause is in that USVFS, and the core cannot remove it. The one of the Full release does not have this lock.
- `LdrRegisterDllNotification` calls the core while Windows holds the loader lock, and Microsoft does not promise that calls to other modules are safe there. The core changes only the import table of the new plugin at that point. It calls `VirtualQuery` and `VirtualProtect`, takes memory from the heap and takes one lock of its own, and nothing that holds this lock calls the loader. One test loads and frees plugins in six threads while they search and while the answers end. It loaded them 44,684 times in 100 processes without a hang. `[AddressLists]` has used the notification since an earlier release.

The log has the lines `DATA_LIST_START`, `DATA_LIST_GAME` and `DATA_LIST_RESULT`. `shared=` tells whether the rows are used, and `watched=` counts the folders that Windows reports on. `reads=` counts how often the folder was read, `renewed=` counts the rows that got new values, `changed=` has the first names that made the thread read again, and `ended=` tells why the rows ended before the menu. `?changes` means that Windows lost count of the changes, `?read` comes with the error of a search, and `?different` follows a comparison that failed. The counts are also part of the `MissingFiles` row.

Use `Boost-1.2.4.0-rc.17-Sources.zip` with the `Boost-Dependencies-1.2.3.14.zip` of [RC 15](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.14-rc.15) and `cellz.lib`, and build it as the RC 12 section says. `-MissingFileTrial` also runs the new test. Check the result with `python -B tests/check_universal_exports.py --rc17 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc17`.

The test is `tests/DataList.cpp`. It compiles as a plugin and as the program that loads it, and compares every byte, error and row with Windows for 36 kinds of changes, by the plugin and by other programs. One case makes thousands of random changes and fails if a row changed without a report. Two make the thread hang or go on slowly while a plugin asks. One stops a thread between two rows that it renews while another one searches. One lets every allocation after the first replaced function fail, and the thread too, and looks for functions that did not come back. With a folder as the third argument it runs in virtual folders of MO2.

In the USVFS of MO2 2.5.2 `GetCurrentDirectoryA` returns one more than the length of the path. `Session::current` therefore counts the characters itself. Up to 1.2.3.15 the core did not recognize a relative ANSI path there. That changed little, because 319 of 73,470 questions about files went to Windows in a trial with that USVFS (`se632`) and 314 to 347 in trials with the one of the Full release.

Setup 14 turns off a core from RC 4 to RC 16 when it installs the new one. `FullPins.Sound` in the generated `Pins.cs` names the cores that start with FasterSaveAndStartupLoading 2.1.0 and Modex, RC 15 and later. If Undo turns on an older one, Setup warns about that.

For Full, put the core archive, the sources and the dependencies in BASE/fullRC17/release/publish, create BASE/fullRC17/installer and run `python -B -X utf8 -m startup.suite.options.package_full BASE BASE/fullRC17/installer`. The output is fullRC17/release/github.

`package_nexus` accepts only the released DLL, by its hash. A DLL that you build has another build time and debug identifier, so pack the one from the release instead. `package_full` runs in a checkout of tag `v1.2.4.0-rc.17`, because the source ZIP leaves out `verification` and parts of `startup/suite/options`. BASE also needs the MO2 and USVFS files that `build` and `package` in `package_full.py` name, such as BASE/manager5/originals and BASE/release7/publish. They are not part of the release, and each one is checked by its hash.

## RC 16 Full · 1.2.3.15

RC 16 has a new core and a new setup helper. The dependencies, the core INI and the shared MO2 and USVFS files keep the RC 15 pins. The [results](verification/suitePhase3/RESULTS.md#본체-12315--crdw가-없을-때의-폴더-목록) list the trials.

At the start the game walks through eight folders below `Data` and asks Windows for the size of every file. CRDW replaces that walk. Up to 1.2.3.14 the `LiveWalk` module only answered CRDW. Now it also answers the game itself, so a start without CRDW gets shorter too. The two never overlap, because the game does not walk if CRDW does.

- `startup/walkcache/LiveWalk.cpp` puts its functions in the place of `FindFirstFileA`, `FindNextFileA`, `FindClose` and `GetFileAttributesExA` in the import table of the game. It changes no code of the game. The Windows functions are back in the table when the game is ready for input. Everything that can fail with an exception runs before the table changes.
- `startup/walkcache/GameSearch.h` checks the function of the game that calls `FindFirstFileA`. Until then the functions in the table only pass the calls on. The header holds the length and a hash of that function for 1.5.97, 1.6.1170 and 1.7.104. If neither fits, the functions keep passing the calls on and the log says `reason=search`.
- `startup/walkcache/LiveDirectories.h` reads the folders ahead on five threads. It reads them again in every start and stores nothing on the disk. The threads also ask for the size of each file with `GetFileAttributesExA`. The size in the row of a folder is not enough, because NTFS corrects it only under the name through which a file with several names was changed.
- If the game needs a size before a thread has it, the game asks Windows itself. It never waits for one. The log counts these questions as `late`.
- An answer about a size depends on the path alone, so the core does not check which function of the game asks. The path has to be the file that the search returned last, and the question has to come from the thread that walks.
- An answer is what Windows said a moment earlier. If another program changes a file after a thread read it and before the game gets there, the game sees the earlier size or name. The game itself has the same gap for everything that changes after its own question. The core starts with a root only when the game opens it, and it stops reading ahead at 768 folders or 32,768 names.
- If another mod already replaced `GetFileAttributesExA` in the table, the core leaves it alone. The threads then ask for no sizes.
- A folder with a reparse point in it, such as a junction, goes to Windows with everything below it.
- The core compares one of 128 folders and one of 1,024 sizes with Windows. `Audit=1` in `[LiveWalk]` compares all of them and answers nothing. After the first difference Windows answers for every size and for every folder that the game opens from then on. A folder that is already open ends with the names that were read with it.
- The module also reads the animation files of Open Animation Replacer ahead if `OarNameScan` is on. Up to 1.2.3.14 it did so only next to CRDW. Now it does so without CRDW too.
- `Enabled=0` in `[LiveWalk]` turns the module off for CRDW and for the game.

The log has a new row, `SUITE_COMPAT feature=FolderLists`, and a new line, `LIVE_WALK_SIZES`. The row counts the answers about folders and sizes together. `RunResults.cs` shows it as part of the common boost.

Use `Boost-1.2.3.15-rc.16-Sources.zip` with the `Boost-Dependencies-1.2.3.14.zip` of [RC 15](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.14-rc.15) and `cellz.lib`, and build it as the RC 12 section says. Check the result with `python -B tests/check_universal_exports.py --rc16 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc16`. With `-TestStartupSuite`, the build runs `tests/LiveWalk.cpp` if `-WalkTestImage` names a `CRDW.dll`. `-GameTestImages` takes images of the game with readable code and checks `GameSearch.h` against them. The test passes without them.

Setup 13 lists the folder lists as a part of the common boost and turns off a core from RC 4 to RC 15 when it installs the new one.

The RC 16 kit was packed from BASE/fullRC16/release/publish by the `package_full.py` of tag `v1.2.3.15-rc.16`.

## RC 15 Full · 1.2.3.14

RC 15 has a new core, a new setup helper and a new dependency archive. The core INI and the shared MO2 and USVFS files keep the RC 14 pins.

The core replaces FasterSaveAndStartupLoading 2.0.1 with 2.1.0. It also fixes the crash that RC 14 had next to that version of the mod and Modex. [The results](verification/suitePhase3/RESULTS.md#본체-12314--공통-가속을-210으로) list the trials.

`Boost-Dependencies-1.2.3.14.zip` of the [release](https://github.com/servaltullius/Skyrim-Startup-Boost/releases/tag/v1.2.3.14-rc.15) contains the source of 2.1.0 (SHA-256 `42726d5dfce844329c7ffdc6f58ca026568081526e8eae737d8b114aef957a8e`). The rest of the archive is the same as in `Boost-Dependencies-1.2.3.1.zip` of Test 6, which contains 2.0.1. To get the source from its author, keep the line endings that `PINS` in `startup/suite/nexus_sources.py` expects.

```powershell
git clone -c core.autocrlf=false -b v2.1.0 https://github.com/theosw/FasterSaveAndStartupLoading .local/audit8/FasterSaveAndStartupLoading-2.1.0
```

`nexus_sources.py` changes that source while it generates the build input. The checkout stays as it is.

- `prepare_streams` lets PluginFileMap work together with StreamCeilingFix. Both replace the stream functions that the game imports, and 2.1.0 stands aside if another module came first. Now PluginFileMap goes on top if every changed import belongs to the C runtime or to a build of StreamCeilingFix that `startup/suite/StreamCeiling.h` lists (1.0.1 and 1.0.2). It calls the function below it for each stream that it did not open. It never looks into such a stream, because StreamCeilingFix hands out pointers that the C runtime does not know. It still stands aside for any other module and for any other build of StreamCeilingFix. The core recognizes a build by its link time, its size, and a hash of its functions (`ImageKey::ofFunctions`). The hash ends at the last function, because the rest of `.text` holds an address that differs in each start.
- `prepare_streams` also makes the streams of PluginFileMap safe for other plugins. They are not C runtime streams either. Upstream keeps the read position where the C runtime expects the file number, so a plugin that calls `_fileno` and `_get_osfhandle` on a stream of the game ends the game. Here such a stream looks closed, with the file number -2. The C runtime then reports an error. It ends the program for -1.
- The summary line of PluginFileMap keeps the format that every released Setup reads.
- `prepare_forms` gives FormArray718BatchReverse an audit, because upstream has no comparison for it. The game then builds the array itself, and the core checks that a call only adds to the front. The summary ends with `order=`, a hash of the form IDs in the array. A start with the audit and one without it have to print the same value. An array that has entries but no memory counts as an anomaly. `tests/FormOrder.cpp` covers these cases.
- `adapt` turns `IOManagerFastMap` and `AllFormsTablePresize` off unless the INI has `Enabled=1` in the section of that name. The first replaces a table of the engine for the whole session and compares only the number of entries. The second changes the order in which the game walks through all forms.
- `Audit=1` in `[DataLoader]` makes every module compare each answer with the original function.

The Modex boost had made that very call. `startup/records/CellInput.h` may use an index of cells only if the index belongs to the file that the game has open. `Nexus::openedFile` gives it the handle if PluginFileMap opened the stream. If the C runtime opened it, the C runtime gives the handle. Nobody can tell which file any other stream reads, so Modex then walks the cells itself. This is the case with the original FasterSaveAndStartupLoading 2.1.0. The core reads the memory of a stream with `ReadProcessMemory` before it asks the C runtime, so a stream without memory cannot end the game. `tests/CellInput.cpp` covers each kind of stream.

`tests/PluginStreams.cpp` compares random stream calls with the C runtime. It runs without another module, above a stand-in for StreamCeilingFix, and beside a stand-in with the right name and another build. The streams of the stand-in point into memory without access, so a wrong call ends the test. The test also passes the streams of PluginFileMap to the C runtime itself. `startup/trace/build-msvc.ps1` runs it in every build with `-NexusTrial -TestStartupSuite`.

Use `Boost-1.2.3.14-rc.15-Sources.zip` with `Boost-Dependencies-1.2.3.14.zip` and `cellz.lib`, and build it as the RC 12 section says. Check the result with `python -B tests/check_universal_exports.py --rc15 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc15`.

Setup 12 knows when the core leaves the common boost to the original mod. The core writes `SUITE_MODULE1 module=DataLoader skipped_legacy=1` if FasterSaveAndStartupLoading, PluginFileMap or EnableParentIndex is on, and it does not write `ActiveStartupSuite.Loader.log` in that launch. Up to Setup 11 the result screen called this an incomplete record and asked for another launch, which gave the same result. `RunResults.Original` now holds it, and the common boost row says who does the work.

The RC 15 kit was packed from BASE/fullRC15/release/publish by the `package_full.py` of tag `v1.2.3.14-rc.15`.

## RC 14 Full · 1.2.3.13

RC 14 has a new core, a new core INI and a new setup helper. The dependencies and the shared MO2 and USVFS files keep the RC 13 pins.

The core shortens the start of a large mod setup. [The results](verification/suitePhase3/RESULTS.md#본체-12313--메뉴까지-60초-이하) list the trials.

Four new sections of `startup/suite/RC14.ini` control the new parts. The rest of that file is `Test6.ini`, which every release from Test 7 to RC 13 shipped. Each one has `Enabled` and `Audit`. The defaults in the DLL turn them on.

- `[MissingFiles]` answers when the game or an SKSE plugin asks for a file that does not exist. `startup/missing/Folders.h` lists a folder after Windows reported four absences in it. A name that the list lacks fails at once with the error that Windows gave before. Windows still answers for every name in the list, for every path with a name that a file or folder got or lost meanwhile, and for one absence in 1,024. `startup/missing/Changes.h` has Windows report the changes that any program makes below the game folder and below the folder `overwrite` of MO2. The reports go to an I/O completion port. Windows puts a report there before the call that made the change returns. Right before each answer, `Changes::update` asks `NtQueryIoCompletion` whether a report is waiting and handles it first, so a file that another program has only just made is not missed. A network drive can send its reports late, so the feature stays off if one of the two folders is on one. If one comparison differs, or Windows lost a report, the session stops. To find that folder, `newFiles` in `startup/missing/Install.h` makes a hidden file in `Data`, asks Windows where the file is, and removes it. The feature stays off if one of these steps fails. An earlier build also had other threads open the plugins of the Data folder ahead of the game. In three pairs of trials the game started 0.9 to 1.8 seconds later with it, so this core no longer has it. This feature replaces an import of Open Animation Replacer 3.0.2 that `startup/oar/SuiteAttributes.cpp` needs too. That part accepts the function of `[MissingFiles]` (`MissingFiles::owns`) as the original and calls it.
- `[SteamInput]` makes the first three calls to Steam Input on another thread. Steam sleeps for about a second in them. The game does not get the results of the three calls. `startup/steam/Caller.h` therefore compares the code after the first call with the function of the game that has no use for them. The second and third calls are compared in the same way. Any other caller gets the calls in place, and it waits until the ones on the other thread are done. The other calls to that object, `SteamAPI_RunCallbacks`, and the calls to DirectInput, SetupAPI and XInput that could notice a controller wait until the three are done. Game versions before 1.6.1130 do not use Steam Input. On 1.5.97 the log therefore gives `reason=runtime` for this part.
- `[AddressLists]` gives the plugins that read the address list with `versiondb.h` memory of their own for the nodes of their maps. It works only while SKSE loads the plugins, and only for the eight builds in `startup/lists/AddressLists.cpp`. Another build of such a plugin keeps the process heap. The core recognizes a build when Windows has mapped it and none of its code has run. S.L.A.C.K. (Save and Load Accelerator for SKSE Cosaves) changes five places in the code of PapyrusUtil just before SKSE starts it, so a later look finds a code that differs from the file.
- `[PluginMemory]` gives PGLite and FloatingSubtitles memory of their own for blocks of up to 512 bytes. FloatingSubtitles also holds 440 MB of blocks of 992 bytes for a moment. They stay in the process heap, because with them the game needed up to 460 MB more at its peak and started only 0.1 seconds sooner. It serves the thread that loads the game data, until the main menu, and only PGLite 2.6.0 and FloatingSubtitles 3.2.0.1. It starts when the core gets `kDataLoaded`. SKSE sends that message first to the plugins that lie in the game folder, so a PGLite there has already done its work and keeps the process heap. The same order keeps `[AddressLists]` from plugins in the game folder. Both plugins contain their C runtime, so only they use the heap functions that it replaces in them. A build that imports `HeapValidate` or `HeapWalk`, or lacks one of the four functions, also keeps the process heap. After the menu their blocks come from the process heap again, and each 64 KB goes back to Windows when its last block is free. `Audit=1` leaves the blocks in the process heap, counts the ones that somebody else frees, and overwrites the ones that the plugins free.

To add a build to the last two lists, start the game with `Audit=1` in the section. The log then names every build in `LISTS_IMAGE` or `MEMORY_IMAGE`, with the three numbers of its `ImageKey` (`startup/suite/ImageKey.h`). These are the link time, the size of the image and a hash of its code. Add the build only if the audit found no difference.

One change has no setting, because MinHook gets the same threads. `startup/suite/OwnThreads.h` replaces the Toolhelp snapshot in MinHook. MinHook only needs the threads of its own process, and the snapshot holds those of the whole PC. More than 4,096 threads or an error leads back to the snapshot.

Two parts that work on Open Animation Replacer do the same with fewer cache misses.

- `startup/oar/NameScan.h` compares the last whole 16 bytes of the wanted name with the same bytes of every name in the list. In most cases it reads one cache line of a name. The search in blocks of 32 bytes is gone, and with it the need for AVX2.
- `startup/oar/Refresh.h` remembers the addresses that the last pass over the animation lists read, and has the processor fetch them four lists ahead. It never reads them, so an address that is no longer valid does no harm.

`startup/suite/build-test6.ps1` builds the four parts with `-Runtime170104` and then copies `RC14.ini` beside the DLL. Use `Boost-1.2.3.13-rc.14-Sources.zip` with the Test 6 dependencies and `cellz.lib`, and build it as the RC 12 section says. Check the result with `python -B tests/check_universal_exports.py --rc14 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc14`.

Setup 11 reads the four new `SUITE_COMPAT` rows as common features (`Entry.Common` in `RunResults.cs`). They serve the whole game, so they do not count as boosted mods. The common boost row counts the ones that the launch used, and the detailed view names them. One that did not apply gives its reason in the list of other features and asks for nothing. A different result still counts as an error.

The RC 14 kit was packed from BASE/fullRC14/release/publish by the `package_full.py` of tag `v1.2.3.13-rc.14`.

## RC 13 Full · 1.2.3.12

RC 13 has a new core and a new setup helper. The core INI, the dependencies and the shared MO2 and USVFS files keep the RC 12 pins. A review of RC 12 after its release found three small faults. None of them changes what a mod computes. Core 1.2.3.12 and Setup 10 fix them.

- `SuiteCompass.cpp` writes `reason=loaded_first` to `CNO_DONE` if Compass Navigation Overhaul loaded before the core. The mod waits 6 seconds while it loads, so the core cannot remove a wait that is already over. The helper now says so and advises MO2. Before, it said that there was nothing to do.
- `RunResults.cs` treated a second thread in Modex, Wheeler or Photo Mode as an error and told the user to stop saving. The core only hands the rest of the work back to the mod in that case. The helper already knew this for the two boosts of Open Animation Replacer.
- `ModexCells.cpp` now stops the background index when it cannot place its hooks. With `early=1` the index kept running until the main menu.

`PG_RULE_RESULT` ended with a fixed `other=0`. It now has `passed`, the number of calls that went to Windows because another thread was inside.

Use `Boost-1.2.3.12-rc.13-Sources.zip` with the Test 6 dependencies and `cellz.lib`, and build it as the RC 12 section says. Check the result with `python -B tests/check_universal_exports.py --rc13 <DLL>` and pack the MO2 archive with `python -B -X utf8 -m startup.suite.package_nexus <DLL-directory> --rc13`.

The RC 13 kit was packed from BASE/fullRC13/release/publish by the `package_full.py` of tag `v1.2.3.12-rc.13`.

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
