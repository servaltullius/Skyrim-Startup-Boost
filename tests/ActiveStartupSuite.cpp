#ifdef STARTUP_SCENE_REGISTRY
#include "../startup/suite/SceneAssignments.h"
#include <thread>
#endif
#include "../startup/suite/SuiteModules.h"
#include "KidIndexFixture.h"
#ifdef STARTUP_QUERY_TRIAL
#include "../startup/kid/QueryCandidates.h"
#endif
#include <MinHook.h>
#include <cstdio>
#include <fstream>
#include <stdexcept>
#include <utility>

namespace {
    // Exercise an Apply failure deterministically without changing executable
    // page permissions. Commit one real hook, leave the suffix queued, and
    // let MinHook handle the entire rollback and every ordinary batch.
    void* failAfter{};
    bool prefixApplied{};
    bool disablePrefix{};
    unsigned failRecovery{}, applyAttempts{}, failSnapshots{};
    MH_STATUS applyWithFault() {
        ++applyAttempts;
        if (failSnapshots) {
            --failSnapshots;
            return MH_ERROR_MEMORY_ALLOC;
        }
        if (auto target = std::exchange(failAfter, nullptr)) {
            prefixApplied = (disablePrefix ? MH_DisableHook(target) : MH_EnableHook(target)) == MH_OK;
            return MH_ERROR_MEMORY_PROTECT;
        }
        if (failRecovery) {
            --failRecovery;
            return MH_ERROR_MEMORY_PROTECT;
        }
        return MH_ApplyQueued();
    }
}
#define MH_ApplyQueued applyWithFault
#include "../startup/suite/SuiteMinHook.h"
#undef MH_ApplyQueued
#include "../startup/progress/Install.h"

namespace {
    using namespace startup::suite;
    namespace fs = std::filesystem;
    using Hooks = SuiteMinHook;
    #define CHECK(expr) do { if (!(expr)) throw std::runtime_error(#expr); } while (false)

    constexpr std::string_view sections[]{
        "ActiveStartup", "ToolhelpFast", "ChildWalk", "SkyPatcherForms", "Placement",
        "InitWait", "D3DCache", "FontCache", "VMSync", "IniCache", "KidIndex", "CompassWait",
#ifdef STARTUP_OAR_TRIAL
        "OarProjects",
#endif
#ifdef STARTUP_CAST_TRIAL
        "DynamicCastCache",
#endif
#ifdef STARTUP_FILE_TRIAL
        "PluginFiles",
#endif
#ifdef STARTUP_SOURCE_TRIAL
        "SourceLists",
#endif
#ifdef STARTUP_PHASE3
        "WheelerPixels",
#ifdef STARTUP_NEXUS_TRIAL
        "DataLoader", "AsyncGraphics",
#endif
#endif
#ifdef STARTUP_KID_TRIAL
        "KidTrial",
#elif defined(STARTUP_QUERY_TRIAL)
        "KidQueries",
#endif
#ifdef STARTUP_ATTR_TRIAL
        "AttrTrial",
#endif
#ifdef STARTUP_ROOT_TRIAL
        "RootTrial",
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
        "FclCompletion", "OarBatch",
#endif
#ifdef STARTUP_ENGINE_TRIAL
        "GlobalLocations", "MasterSize",
#endif
#ifdef STARTUP_RACE_PROBE
        "RaceModelProbe",
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
        "ArchivePrefetch",
#endif
#ifdef STARTUP_LIVE_WALK
        "LiveWalk",
#endif
#ifdef STARTUP_MISSING_FILES
        "MissingFiles",
#endif
#ifdef STARTUP_STEAM_INPUT
        "SteamInput",
#endif
#ifdef STARTUP_ADDRESS_LISTS
        "AddressLists",
#endif
#ifdef STARTUP_PLUGIN_MEMORY
        "PluginMemory",
#endif
#ifdef STARTUP_MENU_FACES
        "MenuFaces",
#endif
#ifdef STARTUP_IMAGE_TRIAL
        "Images",
#endif
#ifdef STARTUP_PG_RULES
        "PgRules",
#endif
#ifdef STARTUP_MODEX_CELLS
        "ModexCells",
#endif
#ifdef STARTUP_OAR_NAME_SCAN
        "OarNameScan",
#elif defined(STARTUP_OAR_LENGTH)
        "OarStringLength",
#endif
    };
    static_assert(std::size(sections) == moduleCount);

    void checkDefaults(const Config& cfg) {
        CHECK(cfg.enabled && cfg.extended);
        for (std::size_t i = 0; i < moduleCount; ++i) {
            const auto id = static_cast<Module>(i);
#ifdef STARTUP_RACE_PROBE
            if (id == Module::RaceModelProbe
#ifdef STARTUP_ARCHIVE_TRIAL
                || id == Module::ArchivePrefetch
#endif
#ifdef STARTUP_LIVE_WALK
                || id == Module::LiveWalk
#endif
#ifdef STARTUP_MENU_FACES
                || id == Module::MenuFaces
#endif
#ifdef STARTUP_IMAGE_TRIAL
                || id == Module::Images
#endif
#ifdef STARTUP_PG_RULES
                || id == Module::PgRules
#endif
#ifdef STARTUP_MODEX_CELLS
                || id == Module::ModexCells
#endif
#ifdef STARTUP_OAR_NAME_SCAN
                || id == Module::OarNameScan
#elif defined(STARTUP_OAR_LENGTH)
                || id == Module::OarStringLength
#endif
            ) {
                CHECK(!cfg.allows(id) && !cfg.audit(id));
                continue;
            }
#endif
#ifdef STARTUP_ENGINE_TRIAL
            if (id == Module::MasterSize || id == Module::GlobalLocations) {
                CHECK(!cfg.allows(id) && !cfg.audit(id));
                continue;
            }
#endif
#if defined(STARTUP_QUERY_TRIAL) && !defined(STARTUP_BETA2)
            if (id == Module::KidQueries) {
                CHECK(!cfg.allows(id) && !cfg.audit(id));
                continue;
            }
#endif
#ifdef STARTUP_ATTR_TRIAL
            if (id == Module::AttrTrial) {
                CHECK(!cfg.allows(id) && !cfg.audit(id));
                continue;
            }
#endif
#ifdef STARTUP_ROOT_TRIAL
            if (id == Module::RootTrial) {
                CHECK(!cfg.allows(id) && !cfg.audit(id));
                continue;
            }
#endif
#if defined(STARTUP_OAR_FCL_TRIAL) && !defined(STARTUP_BETA2)
            if (id == Module::FclCompletion || id == Module::OarBatch) {
                CHECK(!cfg.allows(id) && !cfg.audit(id));
                continue;
            }
#endif
            CHECK(cfg.allows(id) && !cfg.audit(id));
        }
    }

    void configTests() {
#ifdef STARTUP_SCENE_REGISTRY
        CHECK(!parseConfig("").config.sceneRegistry);
        CHECK(!parseConfig("[General]\nSceneRegistry=bad").config.sceneRegistry);
        CHECK(parseConfig("[General]\nSceneRegistry=1").config.sceneRegistry);
        SceneRegistry::Registry reg;
        unsigned value{}, arrivals{};
        std::array<std::thread, 8> threads;
        for (auto& t : threads) t = std::thread([&] {
            SceneRegistry::Worker package;
            for (int i = 0; i < 500; ++i) {
                SceneRegistry::Result out{};
                auto* result = reg.assign(package, &out, [&] {
                    out.node = &value;
                    out.inserted = arrivals++ == 0;
                    return &out;
                });
                auto& destination = *static_cast<unsigned*>(result->node);
                auto old = destination;
                std::this_thread::yield();
                destination = old + 1;
            }
        });
        for (auto& t : threads) t.join();
        CHECK(value == 4000 && reg.inserted == 1 && reg.existing == 3999 && !reg.invalid);
        std::puts("PASS SceneRegistry default off + shared-node caller assignment");
#endif
        checkDefaults(parseConfig("").config);
#ifdef STARTUP_BETA2
        CHECK(parseConfig("[KidTrial]\nEnabled=maybe").invalidValues == 1);
        checkDefaults(parseConfig("[GlobalLocations]\nEnabled=1\n[MasterSize]\nEnabled=1").config);
#elif defined(STARTUP_KID_TRIAL)
        CHECK(!parseConfig("[KidIndex]\nEnabled=1\n[KidTrial]\nAudit=1").config.allows(Module::KidQueries));
        const auto invalid = parseConfig("[KidTrial]\nEnabled=maybe");
        CHECK(invalid.invalidValues == 1 && !invalid.config.allows(Module::KidQueries));
        const auto audit = parseConfig("[KidTrial]\nEnabled=1\nAudit=1").config;
        CHECK(audit.allows(Module::KidQueries) && audit.audit(Module::KidQueries));
#elif defined(STARTUP_QUERY_TRIAL)
        CHECK(!parseConfig("[KidIndex]\nEnabled=1\n[KidQueries]\nAudit=1").config.allows(Module::KidQueries));
        const auto invalid = parseConfig("[KidQueries]\nEnabled=maybe");
        CHECK(invalid.invalidValues == 1 && !invalid.config.allows(Module::KidQueries));
        const auto audit = parseConfig("[KidQueries]\nEnabled=1\nAudit=1").config;
        CHECK(audit.allows(Module::KidQueries) && audit.audit(Module::KidQueries));
#endif
#ifdef STARTUP_BETA1
#ifdef STARTUP_PHASE3
        CHECK(!parseConfig("[General]\nDiscoverRoots=1").config.discoverRoots);
        CHECK(parseConfig("[OarProjects]\nDiscoverRoots=1").config.discoverRoots);
        CHECK(!parseConfig("[OarProjects]\nDiscoverRoots=bad").config.discoverRoots);
#endif
        const auto beta = parseConfig("[OarProjects]\nReuseFileAttributes=0\nAuditFileAttributes=1");
        CHECK(!beta.config.reuseFileAttributes && beta.config.auditFileAttributes);
        CHECK(parseConfig("[General]\nReuseFileAttributes=0").config.reuseFileAttributes);
        CHECK(!parseConfig("[OarProjects]\nAuditFileAttributes=bad").config.auditFileAttributes);
#endif
        const fs::path source{__FILE__};
        auto ini = source.parent_path().parent_path() / L"startup/suite/ActiveStartupSuite.ini";
#ifdef STARTUP_BETA2
        ini.replace_filename("Beta2.ini");
#endif
        // MSVC without /FC can emit a relative __FILE__. A standalone rerun
        // outside the source tree uses the copy shipped beside the built DLL.
        if (source.is_relative() && !fs::is_regular_file(source))
            ini = imagePath(nullptr).parent_path() / L"ActiveStartupSuite.ini";
        const auto shipped = readConfig(ini);
        CHECK(shipped.status == ReadStatus::ok && !shipped.invalidValues);
        checkDefaults(shipped.config);
#ifdef STARTUP_FILE_TRIAL
        CHECK(!shipped.config.mappedReads);
        CHECK(!parseConfig("[General]\nMappedReads=1").config.mappedReads);
        CHECK(parseConfig("[PluginFiles]\nMappedReads=1").config.mappedReads);
        CHECK(!parseConfig("[PluginFiles]\nMappedReads=invalid").config.mappedReads);
#endif
        const auto values = parseConfig(
            "\xEF\xBB\xBF ; comment\r\n# more\r\n[ cHiLdWaLk ] # section\r\n"
            " Enabled = oFF ; disabled\nAUDIT = YeS\r[FoNTCache]\nAudit = TrUe#comment\n"
            "[SkyPatcherForms]\nAudit=ON\n[INICACHE]\nExtended=No\nAudit=1\n"
            "[unknown]\nEnabled=0\n[General]\nEnabled=true\n");
        CHECK(!values.invalidValues);
        const auto& cfg = values.config;
        CHECK(cfg.enabled && !cfg.allows(Module::ChildWalk) && cfg.audit(Module::ChildWalk));
        CHECK(cfg.audit(Module::FontCache) && cfg.audit(Module::SkyPatcherForms));
        CHECK(cfg.audit(Module::IniCache) && !cfg.extended);
        CHECK(cfg.allows(Module::IniCache));
        for (auto token : {"0", "FaLsE", "OFF", "no"}) CHECK(parseBool(token) == false);
        for (auto token : {"1", "TrUe", "on", "YeS"}) CHECK(parseBool(token) == true);
        for (auto token : {"", "2", "-1", "01", "0x1", "1x", "enabled", "false more", "y", "ONN"})
            CHECK(!parseBool(token));
        const auto bad = parseConfig("[General]\nEnabled=0\nEnabled=2\n[IniCache]\nAudit=maybe\nExtended=\n");
        CHECK(bad.invalidValues == 3 && !bad.config.enabled && bad.config.extended);
        CHECK(!bad.config.audit(Module::IniCache));
        const auto last = parseConfig("[IniCache]\nExtended=0\nExtended=true\nAudit=0\n");
        CHECK(last.config.extended && !last.config.audit(Module::IniCache));
        std::puts("PASS defaults, shipped INI, BOM, comments, whitespace, case, strict bool and duplicates");
        for (const auto broken : {"[General", "[", "[IniCache] tail"}) {
            const auto general = parseConfig(std::string("[General]\nEnabled=0\n") + broken + "\nEnabled=1");
            CHECK(!general.config.enabled);
            const auto cache = parseConfig(std::string("[IniCache]\n") + broken + "\nEnabled=no\nAudit=1\nExtended=0");
            CHECK(cache.config.allows(Module::IniCache) && !cache.config.audit(Module::IniCache) && cache.config.extended);
        }
        std::puts("PASS malformed headers clear both General and module scope");

        std::string off = "[General]\nEnabled=1\n";
        for (const auto name : sections) off += "[" + std::string(name) + "]\nEnabled=0\n";
        CHECK(!needsMenu(parseConfig(off).config));
        for (std::size_t i = 0; i < moduleCount; ++i) {
            const auto one = static_cast<Module>(i);
            const auto text = off + "[" + std::string(sections[i]) + "]\nEnabled=yes\n";
            const auto selected = parseConfig(text).config;
            const auto disabled = parseConfig(text + "[GENERAL]\nEnabled=0\n").config;
            CHECK(!needsMenu(disabled));
            bool trialMenu=false;
#ifdef STARTUP_RACE_PROBE
            trialMenu=one==Module::RaceModelProbe;
#ifdef STARTUP_ARCHIVE_TRIAL
            trialMenu=trialMenu || one==Module::ArchivePrefetch;
#endif
#ifdef STARTUP_LIVE_WALK
            trialMenu=trialMenu || one==Module::LiveWalk;
#endif
#ifdef STARTUP_MISSING_FILES
            trialMenu=trialMenu || one==Module::MissingFiles;
#endif
#ifdef STARTUP_PLUGIN_MEMORY
            trialMenu=trialMenu || one==Module::PluginMemory;
#endif
#ifdef STARTUP_MENU_FACES
            trialMenu=trialMenu || one==Module::MenuFaces;
#endif
#ifdef STARTUP_IMAGE_TRIAL
            trialMenu=trialMenu || one==Module::Images;
#endif
#ifdef STARTUP_PG_RULES
            trialMenu=trialMenu || one==Module::PgRules;
#endif
#ifdef STARTUP_MODEX_CELLS
            trialMenu=trialMenu || one==Module::ModexCells;
#endif
#ifdef STARTUP_OAR_NAME_SCAN
            trialMenu=trialMenu || one==Module::OarNameScan;
#elif defined(STARTUP_OAR_LENGTH)
            trialMenu=trialMenu || one==Module::OarStringLength;
#endif
#endif
#ifdef STARTUP_OAR_TRIAL
            trialMenu=trialMenu || one==Module::OarProjects;
#endif
#ifdef STARTUP_QUERY_TRIAL
            trialMenu=trialMenu || one==Module::KidQueries;
#endif
#ifdef STARTUP_ATTR_TRIAL
            trialMenu=trialMenu || one==Module::AttrTrial;
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
            trialMenu=trialMenu || one==Module::FclCompletion;
#endif
#ifdef STARTUP_ENGINE_TRIAL
            trialMenu=trialMenu || one==Module::GlobalLocations;
#endif
            CHECK(needsMenu(selected) == (trialMenu || one == Module::InitWait || one == Module::Placement ||
                                          one == Module::SkyPatcherForms || one == Module::KidIndex));
#ifdef STARTUP_ADDRESS_LISTS
            // It works before the menu. Only its audit goes on until then.
            if (one == Module::AddressLists) CHECK(needsMenu(parseConfig(text + "Audit=1\n").config));
#endif
            for (std::size_t j = 0; j < moduleCount; ++j) {
                const auto id = static_cast<Module>(j);
                CHECK(selected.allows(id) == (j == i));
                CHECK(!disabled.allows(id));
            }
        }
        std::printf("PASS %zu independent module toggles, master kill switch and menu subscription\n",moduleCount);
    }

    void candidateTests() {
        CHECK(checkKidIndex());
        Startup::Patterns patterns;
        patterns.add("abc",0);
        patterns.add("BC",63);
        patterns.add("armor",64);
        patterns.add("mor",128);
        patterns.add("new",127);
        patterns.build();
        Startup::Candidates mask(129);
        patterns.scan("prefix_AbC",mask);
        CHECK(mask.contains(0) && mask.contains(63) && !mask.contains(64));
        std::vector<std::size_t> visited;
        mask.ordered([&](auto id) {
            visited.push_back(id);
            if (id==63) patterns.scan("armor",mask);
            if (id==64) patterns.scan("new_abc",mask);
        });
        CHECK(visited==std::vector<std::size_t>({0,63,64,127,128}));
        std::puts("PASS KID suffixes, case folding and chained keywords across word boundaries");
    }

    struct Scratch {
        fs::path root = imagePath(nullptr).parent_path() /
            (L"SuiteTest-" + std::to_wstring(GetCurrentProcessId()) + L"-" + std::to_wstring(GetTickCount64()));
        PluginPaths paths{root / L"ActiveStartupSuite.dll", root / L"Plugins"};
        fs::path ini = root / L"ActiveStartupSuite.ini";
        fs::path fallback = paths.plugins / ini.filename();
        fs::path localDll = root / L"SkyrimChildWalk.dll";
        fs::path otherDll = paths.plugins / L"StartupFontCache.dll";
        Scratch() {
            CHECK(fs::create_directory(root));
#ifdef STARTUP_COMBO_TRIAL
            // Register before any later check can abort, even with piped stdout.
            std::printf("RECYCLE %s\n",root.filename().string().c_str());
            std::fflush(stdout);
#endif
            CHECK(fs::create_directory(paths.plugins));
        }
        ~Scratch() {
#ifndef STARTUP_COMBO_TRIAL
            std::error_code error;
            for (const auto& file : {ini, fallback, localDll, otherDll, paths.plugins, root}) fs::remove(file, error);
#endif
        }
        static void write(const fs::path& path, std::string_view bytes) {
            std::ofstream output(path, std::ios::binary);
            output << bytes;
            output.close();
            CHECK(output.good());
        }
    };

    void fileTests() {
        Scratch files;
        const auto missing = files.paths.read();
        CHECK(missing.status == ReadStatus::missing);
        checkDefaults(missing.config);
        files.write(files.fallback, "[FontCache]\nEnabled=no\n");
        CHECK(!files.paths.read().config.allows(Module::FontCache));
        std::string data = "\xEF\xBB\xBF[General]\r\nEnabled=0\r\n;";
        data.resize(maxIniBytes, 'a');
        files.write(files.ini, data);
        const auto full = files.paths.read();
        CHECK(full.status == ReadStatus::ok && !full.config.enabled);
        const auto whileOpen = [&](DWORD access, DWORD share) {
            const auto handle = CreateFileW(files.ini.c_str(), access, share, nullptr, OPEN_EXISTING,
                                            FILE_ATTRIBUTE_NORMAL, nullptr);
            CHECK(handle != INVALID_HANDLE_VALUE);
            const auto result = files.paths.read();
            CHECK(CloseHandle(handle));
            return result;
        };
        const auto writer = whileOpen(GENERIC_WRITE | DELETE, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE);
        CHECK(writer.status == ReadStatus::ok && !writer.config.enabled);
        const auto blocked = whileOpen(GENERIC_WRITE, 0);
        CHECK(blocked.status == ReadStatus::ioError);
        checkDefaults(blocked.config);
        std::puts("PASS open writer preserves kill switch, exclusive handle returns ioError without fallback");
        data += 'b';
        files.write(files.ini, data);
        const auto large = files.paths.read();
        CHECK(large.status == ReadStatus::tooLarge && parseConfig(data).status == ReadStatus::tooLarge);
        checkDefaults(large.config);
        std::puts("PASS Win32 read, absent file, fallback, 65536 accepted, 65537 rejected");
        // Map our own host image under a legacy name, without executing an initializer.
        CHECK(fs::copy_file(imagePath(nullptr), files.localDll));
        files.write(files.otherDll, "");
        CHECK(files.paths.legacyPresent(L"SkyrimChildWalk.dll"));
        CHECK(files.paths.legacyPresent(L"StartupFontCache.dll"));
        CHECK(files.paths.legacyPresent(L"kernel32.dll"));
        CHECK(!files.paths.legacyPresent(L"StartupVMSync.dll"));
        std::puts("PASS DLL directory, executable plugin directory and loaded-module detection");
        CHECK(!legacyLoaded(Module::ChildWalk));
        const auto module = LoadLibraryExW(files.localDll.c_str(), nullptr, DONT_RESOLVE_DLL_REFERENCES);
        CHECK(module);
        const bool found = legacyLoaded(Module::ChildWalk);
        const bool unrelated = legacyLoaded(Module::FontCache);
        CHECK(FreeLibrary(module));
        CHECK(found && !unrelated && !legacyLoaded(Module::ChildWalk));
        std::puts("PASS legacyLoaded distinguishes file presence, late load and unload");
    }

    void legacyTests() {
        auto expect = [](Module id, std::initializer_list<std::wstring_view> names) {
            for (auto name : names) {
                std::size_t matches{};
                for (const auto& file : legacyFiles) {
                    if (name == file.filename) {
                        CHECK(file.module == id);
                        ++matches;
                    }
                }
                CHECK(matches == 1);
            }
        };
        expect(Module::ActiveStartup, {L"ActiveStartup.dll", L"ActiveStartupCore.dll", L"ActiveStartupTraining.dll"});
        expect(Module::ToolhelpFast, {L"ActiveToolhelpFast.dll"});
        expect(Module::ChildWalk, {L"SkyrimChildWalk.dll"});
        expect(Module::SkyPatcherForms, {L"SkyrimStartupForms.dll", L"SkyrimStartupFormsLocal.dll",
                                        L"SkyrimStartupFormsPrepared.dll"});
        expect(Module::Placement, {L"SkyrimStartupPlacement.dll", L"SkyrimStartupSchedule.dll",
                                   L"SkyrimStartupHandoff.dll", L"SkyrimStartupComplement.dll"});
        expect(Module::InitWait, {L"SkyrimStartupWait.dll"});
        expect(Module::D3DCache, {L"StartupD3DCache.dll"});
        expect(Module::FontCache, {L"StartupFontCache.dll"});
        expect(Module::VMSync, {L"StartupVMSync.dll"});
        expect(Module::IniCache, {L"SkyrimLoadTrace.dll", L"SkyrimLoadTraceIniPlus.dll", L"SkyrimLoadTraceSuite.dll",
                                  L"SkyrimLoadTraceIniFast.dll", L"SkyrimLoadTraceIniAudit.dll"});
#ifdef STARTUP_PHASE3
        expect(Module::WheelerPixels, {L"SkyrimStartupPixels.dll", L"SkyrimStartupPixelsLocal.dll",
                                       L"SkyrimStartupPixelsPrepared.dll"});
#ifdef STARTUP_NEXUS_TRIAL
        expect(Module::DataLoader, {L"FasterSaveAndStartupLoading.dll", L"PluginFileMap.dll", L"EnableParentIndex.dll"});
        expect(Module::AsyncGraphics, {L"AsyncShaderStartup.dll"});
        CHECK(std::size(legacyFiles) == 28);
#else
        CHECK(std::size(legacyFiles) == 24);
#endif
        std::puts("PASS Wheeler standalone variants and existing legacy DLL aliases");
#else
        CHECK(std::size(legacyFiles) == 21);
        std::puts("PASS 21/21 legacy DLL aliases mapped to the correct module");
#endif
    }

    using Function = int (*)(int);
    __declspec(noinline) int a(int x) { return x * 17 + 2; }
    __declspec(noinline) int b(int x) { return x * 23 + 4; }
    __declspec(noinline) int c(int x) { return x * 31 + 7; }
    __declspec(noinline) int unbound(int x) { return x * 41 + 8; }
    Function originalA{}, originalB{}, originalC{};
    int hookA(int x) { return originalA(x) + 100; }
    std::atomic_bool activeB{true};
    int hookB(int x) { return originalB(x) + (activeB.load() ? 200 : 0); }
    int hookC(int x) { return originalC(x) + 300; }
    void* bindTarget(Function target, Function hook, Function& original) {
        auto address = reinterpret_cast<void*>(target);
        void* prior{};
        CHECK(MH_CreateHook(address, reinterpret_cast<void*>(hook), &prior) == MH_OK);
        original = reinterpret_cast<Function>(prior);
        return address;
    }

    void hookTests() {
        CHECK(MH_Initialize() == MH_OK);
        CHECK(Hooks::initialize() == MH_OK);
        CHECK(Hooks::initialize() == MH_OK);
        auto first = bindTarget(a, hookA, originalA);
        auto second = bindTarget(b, hookB, originalB);
        auto third = bindTarget(c, hookC, originalC);
        Function volatile callA = a, callB = b, callC = c;
        void* both[]{first, second};
        void* onlyB[]{second};
        void* onlyC[]{third};
        void* invalid[]{first, nullptr};
        CHECK(Hooks::enableTargets(invalid) != MH_OK);
        CHECK(Hooks::enableTargets(both) == MH_OK);
        CHECK(callA(1) == 119 && callB(1) == 227 && callC(1) == 38);
        CHECK(Hooks::disableTargets(invalid) != MH_OK);
        CHECK(MH_ApplyQueued() == MH_OK);
        CHECK(callA(1) == 119 && callB(1) == 227 && callC(1) == 38);
        std::puts("PASS MinHook already initialized, repeated initialize and null rejection");
        CHECK(Hooks::disableTargets(onlyB) == MH_OK);
        for (int i = 0; i < 10000; ++i) {
            CHECK(callA(i) == i * 17 + 102);
            CHECK(callB(i) == i * 23 + 4);
        }
        std::puts("PASS real MinHook coexistence: B disabled, A remained active 10000/10000");

        auto missing = reinterpret_cast<void*>(&unbound);
        void* badEnable[]{first, second, missing};
        CHECK(Hooks::enableTargets(badEnable) == MH_ERROR_NOT_CREATED);
        CHECK(Hooks::enableTargets(onlyC) == MH_OK);
        CHECK(callA(1) == 119 && callB(1) == 27 && callC(1) == 338);
        void* badDisable[]{first, second, missing};
        CHECK(Hooks::disableTargets(badDisable) == MH_ERROR_NOT_CREATED);
        CHECK(Hooks::disableTargets(onlyC) == MH_OK);
        CHECK(callA(1) == 119 && callB(1) == 27 && callC(1) == 38);
        std::puts("PASS uncreated target: both queue directions restored before the next module");

        CHECK(Hooks::disableTargets(both) == MH_OK);
        failAfter = first;
        CHECK(Hooks::enableTargets(both) == MH_ERROR_MEMORY_PROTECT);
        CHECK(prefixApplied && callA(1) == 19 && callB(1) == 27);
        CHECK(Hooks::enableTargets(onlyC) == MH_OK);
        CHECK(callA(1) == 19 && callB(1) == 27 && callC(1) == 338);
        CHECK(Hooks::disableTargets(onlyC) == MH_OK);
        std::puts("PASS injected Apply failure: real applied prefix undone, queued suffix cleared, C enabled");

        const auto before = applyAttempts;
        failAfter = first;
        failRecovery = 1;
        CHECK(Hooks::enableTargets(both) == MH_ERROR_MEMORY_PROTECT);
        CHECK(prefixApplied && applyAttempts == before + 2 && callA(1) == 119 && callB(1) == 27);
        CHECK(Hooks::enableTargets(onlyC) == MH_OK);
        CHECK(applyAttempts == before + 4 && callA(1) == 19 && callB(1) == 27 && callC(1) == 338);
        std::puts("PASS rollbackPending: failed rollback retried separately before enabling C");

        CHECK(Hooks::enableTargets(both) == MH_OK);
        disablePrefix = true;
        failAfter = first;
        CHECK(Hooks::disableTargets(both) == MH_ERROR_MEMORY_PROTECT);
        CHECK(prefixApplied && callA(1) == 119 && callB(1) == 227);
        CHECK(Hooks::disableTargets(onlyC) == MH_OK);
        CHECK(callA(1) == 119 && callB(1) == 227 && callC(1) == 38);
        CHECK(Hooks::disableTargets(both) == MH_OK);
        CHECK(callA(1) == 19 && callB(1) == 27);
        std::puts("PASS partial disable: prefix re-enabled, suffix intact, retry succeeded");
        disablePrefix=false;
        auto retry=[&](bool valid, unsigned failures, unsigned expectedCreates, unsigned expectedAttempts) {
            unsigned creates{}, attempts{};
            activeB=false;
            FclCompletion::installClock(onlyB, activeB, [&] {
                return ++creates<=failures ? MH_ERROR_MEMORY_ALLOC : MH_OK;
            }, [&]{return valid;}, [&](int, const HookAttempt&, MH_STATUS){ ++attempts; });
            CHECK(creates==expectedCreates && attempts==expectedAttempts);
            return activeB.load();
        };
        CHECK(Hooks::enableTargets(onlyC)==MH_OK);
        failSnapshots=1;
        CHECK(retry(true,0,1,2) && callB(1)==227 && callC(1)==338);
        CHECK(Hooks::disableTargets(onlyB)==MH_OK);
        failSnapshots=1;
        CHECK(!retry(false,0,1,2) && callB(1)==27);
        CHECK(!retry(true,2,2,2) && callB(1)==27);
        CHECK(retry(true,1,2,2) && callB(1)==227);
        CHECK(Hooks::disableTargets(onlyB)==MH_OK);
        failAfter=second;
        failRecovery=1;
        CHECK(!retry(true,0,1,1) && prefixApplied && callB(1)==27);
        CHECK(Hooks::disableTargets(onlyC)==MH_OK && callB(1)==27 && callC(1)==38);
        bool reported{};
        try {
            FclCompletion::installClock(onlyB,activeB,[]{ return MH_OK; },[]{ return true; },
                [](int,const HookAttempt&,MH_STATUS){ throw std::runtime_error("diagnostic failure"); });
        } catch (const std::runtime_error&) { reported=true; }
        CHECK(reported && activeB.load() && callB(1)==227);
        CHECK(activeB.exchange(false) && callB(1)==27 && Hooks::disableTargets(onlyB)==MH_OK);
        activeB=true;
        CHECK(callB(1)==27);
        std::puts("PASS FCL ownership survives diagnostic failure and gates partially active hooks");
        std::puts("PASS FCL transient creation/activation, changed target, persistent failure and failed rollback");
    }
}

int main() {
    try {
        configTests();
        candidateTests();
#ifdef STARTUP_QUERY_TRIAL
        struct Keyword { std::string formEditorID; };
        Keyword a{"name"}, b{"long name"}, c{"name"}, d{"한글"}, e{""};
        std::vector<Keyword*> first{&a, &b}, second{&d, &e};
        KidQueries::Candidates<decltype(first)> index;
        CHECK(index.select(first, "name")->back() == &a);
        first.push_back(&c);
        const auto& duplicates = *index.select(first, "name");
        CHECK(duplicates.size() == 2 && duplicates.front() == &a && duplicates.back() == &c);
        CHECK(index.select(first, "x")->empty());
        first.resize(1);
        CHECK(index.select(first, "name")->size() == 1);
        CHECK(index.select(second, "한글")->back() == &d);
        CHECK(index.select(second, "")->back() == &e);
        std::vector<Keyword*> replacement{&b, &a};
        second.swap(replacement);
        CHECK(index.select(second, "한글")->empty());
        CHECK(index.select(second, "name")->back() == &a);
        second.push_back(nullptr);
        CHECK(!index.select(second, "name"));
        KidQueries::Misses misses;
        misses.begin(&a, &first);
        CHECK(!misses.known(&c));
        misses.remember(&c);
        CHECK(misses.known(&c) && misses.same(&a, &first));
        CHECK(!misses.same(&a, &second) && !misses.same(&b, &first));
        misses.begin(&a, &first);
        CHECK(!misses.known(&c));
        std::puts("PASS KID query order, growth, shrink, empty and Unicode IDs, graph scope");
#endif
        fileTests();
        legacyTests();
        hookTests();
        std::puts("ActiveStartupSuite PASS");
        return 0;
    } catch (const std::exception& error) {
        std::fprintf(stderr, "FAIL %s\n", error.what());
        return 1;
    }
}
