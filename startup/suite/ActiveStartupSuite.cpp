#include "PCH.h"
#include "SuiteModules.h"
#include "StreamCeiling.h"
#include "SuiteMinHook.h"
#ifdef STARTUP_SCENE_REGISTRY
#include "SceneRegistry.h"
#endif
#ifdef STARTUP_OVERLAP_STUDY
#include "../walkcache/OverlapStudy.h"
#endif
#ifdef STARTUP_LOADER_STUDY
#include "../vmsync/LoaderStudy.h"
#endif
#include <atomic>
#include <fstream>

namespace startup::suite {
    namespace FontCache { void rollbackOnLegacyConflict(); }
#ifdef STARTUP_NEXUS_TRIAL
    namespace Nexus {
        void load(const void*, bool (*below)(const void*));
        void dispatch(std::uint32_t);
        void preparePlugins();
        void graphics(Message*);
    }
#endif

    namespace {
        constexpr char name[] = "ActiveStartupSuite";
        constexpr auto runtime = SKSE::RUNTIME_SSE_1_6_1170;
#ifdef STARTUP_RUNTIME_170104
        constexpr auto steam104 = SKSE::RUNTIME_SSE_1_7_104;
        static_assert(SKSE::PluginVersionData{}.versionIndependenceEx &
                      SKSE::PluginVersionData::kVersionIndependentEx_AddressLibraryV5);
#endif
        constexpr bool supports(REL::Version candidate) {
#ifdef STARTUP_RUNTIME_170104
            if (candidate == steam104) return true;
#endif
#ifdef STARTUP_UNIVERSAL
            if (candidate == SKSE::RUNTIME_SSE_1_5_97) return true;
#endif
            return candidate == runtime;
        }
#ifdef STARTUP_RUNTIME_170104
        constexpr REL::Version version{1, 2, 4, 0};
        static_assert(moduleCount == 31);
#elif defined(STARTUP_LIVE_WALK)
        constexpr REL::Version version{1, 2, 3, 1};
        static_assert(moduleCount == 27);
#elif defined(STARTUP_MENU_FACES)
        constexpr REL::Version version{1, 2, 2, 13};
        static_assert(moduleCount == 26);
#elif defined(STARTUP_IMAGE_TRIAL)
        constexpr REL::Version version{1, 2, 2, 12};
        static_assert(moduleCount == 25);
#elif defined(STARTUP_PG_RULES)
        constexpr REL::Version version{1, 2, 2, 11};
        static_assert(moduleCount == 24);
#elif defined(STARTUP_MODEX_CELLS)
        constexpr REL::Version version{1, 2, 2, 9};
        static_assert(moduleCount == 23);
#elif defined(STARTUP_OAR_NAME_SCAN)
        constexpr REL::Version version{1, 2, 2, 8};
        static_assert(moduleCount == 22);
#elif defined(STARTUP_OAR_LENGTH)
        constexpr REL::Version version{1, 2, 2, 1};
        static_assert(moduleCount == 22);
#elif defined(STARTUP_ARCHIVE_TRIAL)
        constexpr REL::Version version{1, 2, 2, 0};
        static_assert(moduleCount == 21);
#elif defined(STARTUP_RACE_PROBE)
        constexpr REL::Version version{1, 2, 1, 15};
        static_assert(moduleCount == 20);
#elif defined(STARTUP_UNIVERSAL)
        constexpr REL::Version version{1, 2, 1, 14};
        static_assert(moduleCount == 19);
#elif defined(STARTUP_SCENE_REGISTRY)
        constexpr REL::Version version{1, 2, 1, 10};
        static_assert(moduleCount == 19);
#elif defined(STARTUP_PIPELINE_TRIAL)
        constexpr REL::Version version{1, 2, 1, 8};
        static_assert(moduleCount == 19);
#elif defined(STARTUP_NEXUS_TRIAL)
        constexpr REL::Version version{1, 2, 1, 9};
        static_assert(moduleCount == 19);
#elif defined(STARTUP_BETA2)
        constexpr REL::Version version{1, 2, 1, 6};
        static_assert(version.pack() == REL::Version{1, 2, 1, 5}.pack() + 1);
        static_assert(moduleCount == 16);
#elif defined(STARTUP_ROOT_TRIAL)
        // SKSE packs the fourth component into four bits. Carry study 16
        // into the next patch instead of advertising 1.2.0.0 again.
        constexpr REL::Version version{1, 2, 1, 0};
        static_assert(version.pack() == REL::Version{1, 2, 0, 15}.pack() + 1);
#elif defined(STARTUP_ENGINE_TRIAL)
        constexpr REL::Version version{1, 2, 1, 5};
        static_assert(version.pack() == REL::Version{1, 2, 1, 4}.pack() + 1);
#elif defined(STARTUP_COMBO_TRIAL)
        constexpr REL::Version version{1, 2, 1, 4};
        static_assert(version.pack() == REL::Version{1, 2, 1, 3}.pack() + 1);
#elif defined(STARTUP_OAR_FCL_TRIAL)
        constexpr REL::Version version{1, 2, 1, 3};
        static_assert(version.pack() == REL::Version{1, 2, 1, 2}.pack() + 1);
#elif defined(STARTUP_KID_TRIAL)
        constexpr REL::Version version{1, 2, 1, 2};
        static_assert(version.pack() == REL::Version{1, 2, 1, 1}.pack() + 1);
#elif defined(STARTUP_ATTR_TRIAL)
        constexpr REL::Version version{1, 2, 1, 1};
        static_assert(version.pack() == REL::Version{1, 2, 1, 0}.pack() + 1);
#elif defined(STARTUP_OVERLAP_STUDY)
        constexpr REL::Version version{1, 2, 0, 15};
#elif defined(STARTUP_LOADER_STUDY)
        constexpr REL::Version version{1, 2, 0, 14};
#elif defined(STARTUP_QUERY_TRIAL)
        constexpr REL::Version version{1, 2, 0, 13};
#elif defined(STARTUP_PHASE3)
        constexpr REL::Version version{1, 2, 0, 7};
#elif defined(STARTUP_BETA1)
        constexpr REL::Version version{1, 2, 0, 6};
#elif defined(STARTUP_SOURCE_TRIAL)
        constexpr REL::Version version{1, 2, 0, 5};
#elif defined(STARTUP_FILE_TRIAL)
        constexpr REL::Version version{1, 2, 0, 4};
#elif defined(STARTUP_CAST_TRIAL)
        constexpr REL::Version version{1, 2, 0, 2};
#elif defined(STARTUP_OAR_TRIAL)
        constexpr REL::Version version{1, 2, 0, 1};
#else
        constexpr REL::Version version{1, 1, 0, 0};
#endif
        using Bus = SKSE::MessagingInterface;
        Config config;
        bool d3dStarted{};
#ifdef STARTUP_UNIVERSAL
        bool early{};
#endif
        std::atomic_flag menuDone{};

        void skipLegacy(Module id) {
            const auto index = static_cast<std::size_t>(id);
            config.modules[index].enabled = false;
            SKSE::log::warn("SUITE_MODULE1 module={} skipped_legacy=1", moduleNames[index]);
        }

        bool canStart(Module id) {
            if (!config.allows(id)) return false;
            if (!legacyLoaded(id)) return true;
            skipLegacy(id);
            return false;
        }

        // Once any module has installed hooks, a failure must not unload this
        // DLL or prevent later modules from restoring their startup state.
        template<class Callback, class... Args>
        void invokeModule(Module id, Callback callback, Args... args) noexcept {
            try { callback(args...); }
            catch (...) {
                SKSE::log::error("SUITE_MODULE1 module={} callback_failed=1",
                                 moduleNames[static_cast<std::size_t>(id)]);
            }
        }

        void finishMenuModules() {
            if (!needsMenu(config) || menuDone.test_and_set()) return;
#ifdef STARTUP_RUNTIME_170104
            text::finish();
#endif
#ifdef STARTUP_OAR_NAME_SCAN
#ifdef STARTUP_MODEX_CELLS
            if (config.allows(Module::ModexCells)) invokeModule(Module::ModexCells, ModexCells::finish);
#endif
#ifdef STARTUP_PG_RULES
            if (config.allows(Module::PgRules)) invokeModule(Module::PgRules, PgRules::finish);
#endif
#ifdef STARTUP_LIVE_WALK
            if (config.allows(Module::LiveWalk)) invokeModule(Module::LiveWalk, LiveWalk::finish);
#endif
#ifdef STARTUP_MISSING_FILES
            if (config.allows(Module::MissingFiles)) invokeModule(Module::MissingFiles, MissingFiles::finish);
#endif
#ifdef STARTUP_ADDRESS_LISTS
            if (config.allows(Module::AddressLists)) invokeModule(Module::AddressLists, AddressLists::finishAudit);
#endif
#ifdef STARTUP_PLUGIN_MEMORY
            if (config.allows(Module::PluginMemory)) invokeModule(Module::PluginMemory, PluginMemory::finish);
#endif
#ifdef STARTUP_MENU_FACES
            if (config.allows(Module::MenuFaces)) invokeModule(Module::MenuFaces, MenuFaces::finish);
#endif
#ifdef STARTUP_IMAGE_TRIAL
            if (config.allows(Module::Images)) invokeModule(Module::Images, Images::finish);
#endif
            if (config.allows(Module::OarNameScan)) invokeModule(Module::OarNameScan, OarNameScan::finish);
#elif defined(STARTUP_OAR_LENGTH)
            if (config.allows(Module::OarStringLength)) invokeModule(Module::OarStringLength, OarStringLength::finish);
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
            if (config.allows(Module::ArchivePrefetch)) invokeModule(Module::ArchivePrefetch, ArchivePrefetch::finish);
#endif
#ifdef STARTUP_RACE_PROBE
            if (config.allows(Module::RaceModelProbe)) invokeModule(Module::RaceModelProbe, RaceModelProbe::finish);
#endif
#ifdef STARTUP_ENGINE_TRIAL
            if (config.allows(Module::GlobalLocations)) invokeModule(Module::GlobalLocations, GlobalLocations::finish);
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
            if (config.allows(Module::FclCompletion)) invokeModule(Module::FclCompletion, FclCompletion::finish);
#endif
#ifdef STARTUP_ATTR_TRIAL
            invokeModule(Module::AttrTrial, AttrTrial::finish);
#endif
#ifdef STARTUP_OVERLAP_STUDY
            invokeModule(Module::SourceLists, OverlapStudy::finish);
#endif
            // InitWait disables waiting atomically and reads counters only on its owner thread.
            if (config.allows(Module::InitWait)) invokeModule(Module::InitWait, InitWait::onMainMenu);
            if (config.allows(Module::Placement)) invokeModule(Module::Placement, Placement::onMainMenu);
            if (config.allows(Module::SkyPatcherForms))
                invokeModule(Module::SkyPatcherForms, SkyPatcherForms::finish);
            if (config.allows(Module::KidIndex)) invokeModule(Module::KidIndex, KidIndex::finish);
#ifdef STARTUP_QUERY_TRIAL
            if (config.allows(Module::KidQueries)) invokeModule(Module::KidQueries, KidQueries::finish);
#endif
#ifdef STARTUP_OAR_TRIAL
            if (config.allows(Module::OarProjects)) invokeModule(Module::OarProjects, OarProjects::finish);
#endif
#ifdef STARTUP_SCENE_REGISTRY
            SceneRegistry::finish();
#endif
            SKSE::log::info("SUITE_MENU1 pid={}", GetCurrentProcessId());
        }

        void startInitWait(Message* m) {
            auto& tramp = SKSE::GetTrampoline();
            // A branch-pool slice need not start at a page boundary. allocate(0)
            // returns base + allocated_size() without consuming any space.
            const auto next = reinterpret_cast<std::uintptr_t>(tramp.allocate(0));
            const auto padding = (8u - (next & 7u)) & 7u;
            if (!next || tramp.allocated_size() + padding + sizeof(std::uintptr_t) > tramp.capacity()) {
                config.modules[static_cast<std::size_t>(Module::InitWait)].enabled = false;
                SKSE::log::error("InitWait disabled: no aligned trampoline slot");
                return;
            }
            if (padding) (void)tramp.allocate(padding);
            InitWait::onInputLoaded(m);
        }

        struct Menu final : RE::BSTEventSink<RE::MenuOpenCloseEvent> {
            RE::BSEventNotifyControl ProcessEvent(const RE::MenuOpenCloseEvent* e,
                RE::BSTEventSource<RE::MenuOpenCloseEvent>* source) override {
                if (e && e->opening && e->menuName == RE::MainMenu::MENU_NAME) {
                    finishMenuModules();
                    if (source) source->RemoveEventSink(this);
                }
                return RE::BSEventNotifyControl::kContinue;
            }
        };

        void listen(Message* m) {
            if (!m) return;
#ifdef STARTUP_NEXUS_TRIAL
            if (m->type == Bus::kPostPostLoad) {
                canStart(Module::DataLoader);
                canStart(Module::AsyncGraphics);
            }
            if (config.allows(Module::DataLoader)) invokeModule(Module::DataLoader, Nexus::dispatch, m->type);
            if (config.allows(Module::AsyncGraphics)) invokeModule(Module::AsyncGraphics, Nexus::graphics, m);
#endif
            auto run = [m](Module id, auto callback) {
                if (config.allows(id)) invokeModule(id, callback, m);
            };
            auto start = [m](Module id, auto callback) {
                if (canStart(id)) invokeModule(id, callback, m);
            };
            auto armListeners = [&] {
#ifdef STARTUP_OAR_TRIAL
                if (config.allows(Module::OarProjects)) invokeModule(Module::OarProjects, OarProjects::start);
#endif
                if (config.allows(Module::KidIndex)) invokeModule(Module::KidIndex, KidIndex::start);
#ifdef STARTUP_QUERY_TRIAL
                if (config.allows(Module::KidQueries)) invokeModule(Module::KidQueries, KidQueries::start);
#endif
#ifdef STARTUP_PHASE3
                start(Module::WheelerPixels, WheelerPixels::onEvent);
#endif
            };
            // Only the menu event ends these.
            auto armMods = [&] {
#ifdef STARTUP_OAR_NAME_SCAN
#ifdef STARTUP_MODEX_CELLS
                if (canStart(Module::ModexCells)) invokeModule(Module::ModexCells, ModexCells::start);
#endif
#ifdef STARTUP_PG_RULES
                if (canStart(Module::PgRules)) invokeModule(Module::PgRules, PgRules::start);
#endif
#ifdef STARTUP_IMAGE_TRIAL
                if (canStart(Module::Images)) invokeModule(Module::Images, Images::start);
#endif
                if (canStart(Module::OarNameScan)) invokeModule(Module::OarNameScan, OarNameScan::start);
#elif defined(STARTUP_OAR_LENGTH)
                if (canStart(Module::OarStringLength)) invokeModule(Module::OarStringLength, OarStringLength::start);
#endif
            };
            switch (m->type) {
            case Bus::kPostLoad:
#ifdef STARTUP_ADDRESS_LISTS
                if (config.allows(Module::AddressLists)) invokeModule(Module::AddressLists, AddressLists::finish);
#endif
#ifdef STARTUP_IMAGE_TRIAL
                if (canStart(Module::Images)) invokeModule(Module::Images, Images::prepare);
#endif
#ifdef STARTUP_RUNTIME_170104
                if (canStart(Module::ModexCells)) invokeModule(Module::ModexCells, ModexCells::probeText);
                if (canStart(Module::KidIndex)) invokeModule(Module::KidIndex, KidIndex::probeText);
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
                if (canStart(Module::ArchivePrefetch)) invokeModule(Module::ArchivePrefetch, ArchivePrefetch::start);
#endif
#ifdef STARTUP_RACE_PROBE
                if (canStart(Module::RaceModelProbe)) invokeModule(Module::RaceModelProbe, RaceModelProbe::start);
#endif
                if (config.allows(Module::CompassWait)) invokeModule(Module::CompassWait, CompassWait::finish);
                d3dStarted = canStart(Module::D3DCache);
                if (d3dStarted) invokeModule(Module::D3DCache, D3DCache::onPostLoad, m);
                break;
            case Bus::kPostPostLoad:
#ifdef STARTUP_OVERLAP_STUDY
                invokeModule(Module::SourceLists, OverlapStudy::post);
#endif
                // Restore the main affinity before Placement samples it.
                run(Module::ActiveStartup, ActiveStartup::onPostPostLoad);
                start(Module::IniCache, IniCache::onPostPostLoad);
                start(Module::Placement, Placement::onPostPostLoad);
                if (d3dStarted) {
                    canStart(Module::D3DCache); // A late conflict still needs the first scan drained.
                    invokeModule(Module::D3DCache, D3DCache::onPostPostLoad, m);
                }
                start(Module::FontCache, FontCache::onPostPostLoad);
                start(Module::VMSync, VMSync::onPostPostLoad);
#ifdef STARTUP_MISSING_FILES
                if (canStart(Module::MissingFiles)) invokeModule(Module::MissingFiles, MissingFiles::start);
#endif
#ifdef STARTUP_LIVE_WALK
                if (canStart(Module::LiveWalk)) {
#ifdef STARTUP_NEXUS_TRIAL
                    if (config.allows(Module::DataLoader) && REL::Module::IsAE())
                        invokeModule(Module::DataLoader, Nexus::preparePlugins);
#endif
                    invokeModule(Module::LiveWalk, LiveWalk::start);
                }
#endif
#ifdef STARTUP_MENU_FACES
                if (canStart(Module::MenuFaces)) invokeModule(Module::MenuFaces, MenuFaces::start);
#endif
#ifdef STARTUP_FILE_TRIAL
                if (config.allows(Module::PluginFiles)) invokeModule(Module::PluginFiles, PluginFiles::start);
#endif
#ifdef STARTUP_STEAM_INPUT
                if (canStart(Module::SteamInput)) invokeModule(Module::SteamInput, SteamInput::start);
#endif
                break;
            case Bus::kInputLoaded:
#ifdef STARTUP_STEAM_INPUT
                if (config.allows(Module::SteamInput)) invokeModule(Module::SteamInput, SteamInput::finish);
#endif
#ifdef STARTUP_LIVE_WALK
                if (config.allows(Module::LiveWalk)) invokeModule(Module::LiveWalk, LiveWalk::inputLoaded);
#endif
#ifdef STARTUP_MISSING_FILES
                if (config.allows(Module::MissingFiles)) invokeModule(Module::MissingFiles, MissingFiles::inputLoaded);
#endif
#ifdef STARTUP_MENU_FACES
                if (config.allows(Module::MenuFaces)) invokeModule(Module::MenuFaces, MenuFaces::finish);
#endif
#ifdef STARTUP_MODEX_CELLS
                if (canStart(Module::ModexCells)) invokeModule(Module::ModexCells, ModexCells::begin);
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
                if (config.allows(Module::ArchivePrefetch)) ArchivePrefetch::cancel();
#endif
#ifdef STARTUP_SCENE_REGISTRY
                if (config.sceneRegistry) SceneRegistry::start();
#endif
#ifdef STARTUP_ENGINE_TRIAL
                if (config.allows(Module::MasterSize)) invokeModule(Module::MasterSize, MasterSize::start);
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
                if (config.allows(Module::FclCompletion)) invokeModule(Module::FclCompletion, FclCompletion::start);
#endif
#ifdef STARTUP_OVERLAP_STUDY
                invokeModule(Module::SourceLists, OverlapStudy::input);
#endif
#ifdef STARTUP_PHASE3
                if (config.allows(Module::OarProjects) && config.reuseFileAttributes && config.discoverRoots)
                    invokeModule(Module::OarProjects, OarProjects::prepare);
#endif
#ifdef STARTUP_FILE_TRIAL
                if (config.allows(Module::PluginFiles)) invokeModule(Module::PluginFiles, PluginFiles::input);
#endif
                if (connectsEarly()) {
                    armListeners();
                    armMods();
                }
                run(Module::ActiveStartup, ActiveStartup::onInputLoaded);
                if (config.allows(Module::Placement)) {
                    canStart(Module::Placement); // Always release an existing main-thread placement.
                    invokeModule(Module::Placement, Placement::onInputLoaded, m);
                }
                start(Module::InitWait, startInitWait);
                start(Module::ChildWalk, ChildWalk::onInputLoaded);
                start(Module::SkyPatcherForms, SkyPatcherForms::onInputLoaded);
                if (config.allows(Module::FontCache)) {
                    if (canStart(Module::FontCache)) invokeModule(Module::FontCache, FontCache::onInputLoaded, m);
                    else invokeModule(Module::FontCache, FontCache::rollbackOnLegacyConflict);
                }
                if (d3dStarted) invokeModule(Module::D3DCache, D3DCache::onInputLoaded, m);
                run(Module::IniCache, IniCache::onInputLoaded);
#ifdef STARTUP_SOURCE_TRIAL
                if (config.allows(Module::SourceLists)) invokeModule(Module::SourceLists, SourceLists::start);
#ifdef STARTUP_LOADER_STUDY
                if (config.allows(Module::SourceLists) && config.allows(Module::VMSync))
                    invokeModule(Module::SourceLists, LoaderStudy::install);
#endif
#endif
#ifdef STARTUP_CAST_TRIAL
                if (config.allows(Module::DynamicCastCache))
                    invokeModule(Module::DynamicCastCache, DynamicCastCache::start);
#endif
                break;
            case Bus::kDataLoaded: {
#ifdef STARTUP_ENGINE_TRIAL
                if (config.allows(Module::MasterSize)) invokeModule(Module::MasterSize, MasterSize::finish);
#endif
#ifdef STARTUP_ROOT_TRIAL
                invokeModule(Module::RootTrial, RootTrial::finish);
#endif
#ifdef STARTUP_LOADER_STUDY
                invokeModule(Module::SourceLists, LoaderStudy::finish);
#endif
#ifdef STARTUP_SOURCE_TRIAL
                if (config.allows(Module::SourceLists)) invokeModule(Module::SourceLists, SourceLists::finish);
#endif
#ifdef STARTUP_FILE_TRIAL
                if (config.allows(Module::PluginFiles)) invokeModule(Module::PluginFiles, PluginFiles::finish);
#endif
#ifdef STARTUP_CAST_TRIAL
                if (config.allows(Module::DynamicCastCache))
                    invokeModule(Module::DynamicCastCache, DynamicCastCache::finish);
#endif
                if (!connectsEarly()) armListeners();
                run(Module::FontCache, FontCache::onDataLoaded);
                if (d3dStarted) invokeModule(Module::D3DCache, D3DCache::onDataLoaded, m);
                run(Module::VMSync, VMSync::onDataLoaded);
                run(Module::ChildWalk, ChildWalk::onDataLoaded);
                run(Module::ToolhelpFast, ToolhelpFast::onDataLoaded);
                run(Module::Placement, Placement::onDataLoaded);
                // SkyPatcher receives this message after us. Keep its index alive.
                bool registered{};
                if (needsMenu(config) && !menuDone.test()) {
                    static Menu menu;
                    if (auto* ui = RE::UI::GetSingleton()) {
                        ui->AddEventSink(&menu);
                        registered = true;
                    } else SKSE::log::warn("Startup menu event source unavailable");
                }
#ifdef STARTUP_MISSING_FILES
                // Nothing would end it at the menu.
                if (!registered && config.allows(Module::MissingFiles))
                    invokeModule(Module::MissingFiles, MissingFiles::finish);
#endif
#ifdef STARTUP_RACE_PROBE
                // It started at kPostLoad. Without the menu event nothing else ends it.
                if (!registered && config.allows(Module::RaceModelProbe))
                    invokeModule(Module::RaceModelProbe, RaceModelProbe::finish);
#endif
#ifdef STARTUP_RUNTIME_170104
                if (!registered) {
                    text::finish();
#ifdef STARTUP_IMAGE_TRIAL
                    if (config.allows(Module::Images)) invokeModule(Module::Images, Images::finish);
#endif
                }
#endif
#ifdef STARTUP_PLUGIN_MEMORY
                // It belongs to the thread that gets this message.
                if (registered && canStart(Module::PluginMemory)) invokeModule(Module::PluginMemory, PluginMemory::start);
#endif
                if (!connectsEarly()) {
                    if (registered) armMods();
                }
#ifdef STARTUP_UNIVERSAL
                else if (!registered) {
#ifdef STARTUP_MODEX_CELLS
                    if (config.allows(Module::ModexCells)) invokeModule(Module::ModexCells, ModexCells::finish);
#endif
#ifdef STARTUP_PG_RULES
                    if (config.allows(Module::PgRules)) invokeModule(Module::PgRules, PgRules::finish);
#endif
#ifdef STARTUP_IMAGE_TRIAL
                    if (config.allows(Module::Images)) invokeModule(Module::Images, Images::finish);
#endif
#ifdef STARTUP_OAR_NAME_SCAN
                    if (config.allows(Module::OarNameScan)) invokeModule(Module::OarNameScan, OarNameScan::finish);
#endif
                }
#endif
#ifdef STARTUP_ATTR_TRIAL
                if (registered && config.allows(Module::AttrTrial)) invokeModule(Module::AttrTrial, AttrTrial::start);
#endif
#ifdef STARTUP_ENGINE_TRIAL
                if (registered && config.allows(Module::GlobalLocations))
                    invokeModule(Module::GlobalLocations, GlobalLocations::start);
#endif
                SKSE::log::info("SUITE_DATA1 pid={} menu={} trampoline={}", GetCurrentProcessId(),
                                int(registered), SKSE::GetTrampoline().allocated_size());
                break;
            }
            case Bus::kPreLoadGame:
            case Bus::kNewGame:
                finishMenuModules();
                break;
            case Bus::kPostLoadGame:
#ifdef STARTUP_PHASE3
                run(Module::WheelerPixels, WheelerPixels::onEvent);
#endif
                run(Module::ChildWalk, ChildWalk::onPostLoadGame);
                run(Module::SkyPatcherForms, SkyPatcherForms::onPostLoadGame);
                break;
            }
        }

        bool load(const SKSE::LoadInterface* skse) {
            HMODULE self{};
            GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                               reinterpret_cast<LPCWSTR>(&load), &self);
            PluginPaths paths{self ? imagePath(self) : std::filesystem::path{},
                              imagePath(nullptr).parent_path() / L"Data\\SKSE\\Plugins"};
            const auto input = paths.read();
            config = input.config;
            if (!config.enabled) {
                // Avoid even the automatic version banner and trampoline allocation.
                if (auto dir = SKSE::log::log_directory())
                    std::ofstream(*dir / L"ActiveStartupSuite.log") << "SUITE_INIT1 disabled=1\n";
                return true;
            }
            SKSE::Init(skse, {.logName = name, .trampoline = true, .trampolineSize = 512});
#ifdef STARTUP_RUNTIME_170104
            if (skse->RuntimeVersion() == steam104) {
                for (const auto id : native104) {
                    const auto i = static_cast<std::size_t>(id);
                    if (config.modules[i].enabled)
                        SKSE::log::info("SUITE_MODULE1 module={} native=runtime_170104", moduleNames[i]);
                    config.modules[i].enabled = false;
                }
                SKSE::log::info("SUITE_RUNTIME version=1.7.104 address_library=5");
            }
#endif
#ifdef STARTUP_UNIVERSAL
            // SKSE loads one plugin at a time, so a mod that is here already comes first.
            early = REL::Module::IsSE() || std::ranges::any_of(std::array{
                L"Modex.dll", L"OpenAnimationReplacer.dll", L"PGLite.dll", L"po3_KeywordItemDistributor.dll",
                L"po3_PhotoMode.dll", L"wheeler.dll"}, [](auto mod) { return GetModuleHandleW(mod) != nullptr; });
#endif
            const auto capacity = SKSE::GetTrampoline().capacity();
            if (capacity < 256) {
                for (auto id : {Module::FontCache, Module::VMSync, Module::Placement, Module::InitWait, Module::ChildWalk})
                    config.modules[static_cast<std::size_t>(id)].enabled = false;
                SKSE::log::error("Suite trampoline capacity {} < 256, disabling FontCache, VMSync, Placement, InitWait and ChildWalk",
                                 capacity);
            }
            if (input.status == ReadStatus::tooLarge)
                SKSE::log::warn("ActiveStartupSuite.ini exceeds 64 KiB, using defaults");
            if (input.status == ReadStatus::ioError)
                SKSE::log::warn("Cannot read ActiveStartupSuite.ini, using defaults");
            if (input.invalidValues) SKSE::log::warn("Ignored {} invalid INI values", input.invalidValues);
            for (const auto& entry : legacyFiles)
                if (config.allows(entry.module) && paths.legacyPresent(entry.filename)) skipLegacy(entry.module);

            const auto* bus = SKSE::GetMessagingInterface();
            if (!bus || !bus->RegisterListener(listen)) return false;
            if (config.allows(Module::ToolhelpFast) || config.allows(Module::D3DCache)) {
                const auto status = SuiteMinHook::initialize();
                if (status != MH_OK) {
                    config.modules[static_cast<std::size_t>(Module::ToolhelpFast)].enabled = false;
                    config.modules[static_cast<std::size_t>(Module::D3DCache)].enabled = false;
                    SKSE::log::error("Suite MinHook initialization failed: {}", MH_StatusToString(status));
                }
            }
#ifdef STARTUP_UNIVERSAL
            SKSE::log::info("SUITE_ORDER early={}", int(early));
#endif
            SKSE::log::info("SUITE_INIT1 disabled=0 pid={} modules={} ini_audit={} extended={}",
                GetCurrentProcessId(), std::count_if(config.modules.begin(), config.modules.end(),
                    [](const auto& module) { return module.enabled; }),
                int(config.audit(Module::IniCache)), int(config.extended));
#ifdef STARTUP_NEXUS_TRIAL
            if (config.allows(Module::DataLoader)) invokeModule(Module::DataLoader, Nexus::load, skse, StreamCeiling::tested);
#endif
            if (config.allows(Module::CompassWait)) invokeModule(Module::CompassWait, CompassWait::start);
            if (config.allows(Module::ActiveStartup)) invokeModule(Module::ActiveStartup, ActiveStartup::onLoad);
            if (config.allows(Module::ToolhelpFast)) invokeModule(Module::ToolhelpFast, ToolhelpFast::onLoad);
            if (config.allows(Module::Placement)) invokeModule(Module::Placement, Placement::onLoad);
#ifdef STARTUP_ADDRESS_LISTS
            if (config.allows(Module::AddressLists)) invokeModule(Module::AddressLists, AddressLists::start);
#endif
#ifdef STARTUP_MISSING_FILES
            if (config.allows(Module::MissingFiles)) invokeModule(Module::MissingFiles, MissingFiles::load);
#endif
#ifdef STARTUP_OVERLAP_STUDY
            if (config.allows(Module::SourceLists)) invokeModule(Module::SourceLists, OverlapStudy::prepare);
#endif
            return true;
        }
    }

    const Config& settings() noexcept { return config; }
#ifdef STARTUP_UNIVERSAL
    bool connectsEarly() noexcept { return early; }
#endif
}

SKSE_PLUGIN_VERSION = [] {
    SKSE::PluginVersionData v{};
    v.PluginName(startup::suite::name);
    v.PluginVersion(startup::suite::version);
#ifdef STARTUP_RUNTIME_170104
    v.CompatibleVersions({SKSE::RUNTIME_SSE_1_5_97, startup::suite::runtime, startup::suite::steam104});
#elif defined(STARTUP_UNIVERSAL)
    v.CompatibleVersions({SKSE::RUNTIME_SSE_1_5_97, startup::suite::runtime});
#else
    v.CompatibleVersions({startup::suite::runtime});
#endif
    return v;
}();

SKSE_PLUGIN_QUERY(const SKSE::QueryInterface* skse, SKSE::PluginInfo* info) {
    using namespace startup::suite;
    if (!skse || !info || skse->IsEditor() || !supports(skse->RuntimeVersion())) return false;
    *info = {SKSE::PluginInfo::kVersion, name, version.pack()};
    return true;
}

SKSE_PLUGIN_LOAD(const SKSE::LoadInterface* skse) {
    if (!skse || skse->IsEditor() || !startup::suite::supports(skse->RuntimeVersion())) return false;
    return startup::suite::load(skse);
}
