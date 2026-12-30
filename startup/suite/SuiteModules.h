#pragma once

#include "SuiteConfig.h"
#include "CallGraph.h"
#include <array>

namespace startup::suite {
#ifdef STARTUP_NEXUS_TRIAL
    // The file behind a stream that PluginFileMap opened for the game, or null. It stays open as long as the stream.
    namespace Nexus { void* openedFile(void* stream) noexcept; }
#endif
    struct LegacyFile {
        Module module;
        const wchar_t* filename;
    };
    inline constexpr LegacyFile legacyFiles[]{
#ifdef STARTUP_NEXUS_TRIAL
        {Module::DataLoader, L"FasterSaveAndStartupLoading.dll"},
        {Module::DataLoader, L"PluginFileMap.dll"},
        {Module::DataLoader, L"EnableParentIndex.dll"},
        {Module::AsyncGraphics, L"AsyncShaderStartup.dll"},
#endif
#ifdef STARTUP_PHASE3
        {Module::WheelerPixels, L"SkyrimStartupPixels.dll"},
        {Module::WheelerPixels, L"SkyrimStartupPixelsLocal.dll"},
        {Module::WheelerPixels, L"SkyrimStartupPixelsPrepared.dll"},
#endif
        {Module::ActiveStartup, L"ActiveStartup.dll"},
        {Module::ActiveStartup, L"ActiveStartupCore.dll"},
        {Module::ActiveStartup, L"ActiveStartupTraining.dll"},
        {Module::ToolhelpFast, L"ActiveToolhelpFast.dll"},
        {Module::ChildWalk, L"SkyrimChildWalk.dll"},
        {Module::SkyPatcherForms, L"SkyrimStartupForms.dll"},
        {Module::SkyPatcherForms, L"SkyrimStartupFormsLocal.dll"},
        {Module::SkyPatcherForms, L"SkyrimStartupFormsPrepared.dll"},
        {Module::Placement, L"SkyrimStartupPlacement.dll"},
        {Module::Placement, L"SkyrimStartupSchedule.dll"},
        {Module::Placement, L"SkyrimStartupHandoff.dll"},
        {Module::Placement, L"SkyrimStartupComplement.dll"},
        {Module::InitWait, L"SkyrimStartupWait.dll"},
        {Module::D3DCache, L"StartupD3DCache.dll"},
        {Module::FontCache, L"StartupFontCache.dll"},
        {Module::VMSync, L"StartupVMSync.dll"},
        {Module::IniCache, L"SkyrimLoadTrace.dll"},
        {Module::IniCache, L"SkyrimLoadTraceIniPlus.dll"},
        {Module::IniCache, L"SkyrimLoadTraceSuite.dll"},
        {Module::IniCache, L"SkyrimLoadTraceIniFast.dll"},
        {Module::IniCache, L"SkyrimLoadTraceIniAudit.dll"}
    };

    inline std::filesystem::path imagePath(HMODULE image) {
        std::wstring path(32768, L'\0');
        const auto n = GetModuleFileNameW(image, path.data(), static_cast<DWORD>(path.size()));
        if (!n || n >= path.size()) return {};
        path.resize(n);
        return path;
    }

    struct PluginPaths {
        std::filesystem::path dll;
        std::filesystem::path plugins;

        ConfigResult read() const {
            auto ini = dll;
            ini.replace_extension(L".ini");
            if (!dll.empty()) {
                auto result = readConfig(ini);
                if (result.status != ReadStatus::missing) return result;
            }
            return readConfig(plugins / L"ActiveStartupSuite.ini");
        }

        bool legacyPresent(const wchar_t* filename) const {
            const auto exists = [](const std::filesystem::path& path) {
                const auto attr = GetFileAttributesW(path.c_str());
                return attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY);
            };
            return GetModuleHandleW(filename) ||
                   (!dll.empty() && exists(dll.parent_path() / filename)) ||
                   exists(plugins / filename);
        }
    };

    inline bool legacyLoaded(Module id) noexcept {
        for (const auto& entry : legacyFiles)
            if (entry.module == id && GetModuleHandleW(entry.filename)) return true;
        return false;
    }

    inline bool needsMenu(const Config& cfg) noexcept {
#ifdef STARTUP_ENGINE_TRIAL
        if (cfg.allows(Module::GlobalLocations)) return true;
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
        if (cfg.allows(Module::FclCompletion)) return true;
#endif
#ifdef STARTUP_ATTR_TRIAL
        if (cfg.allows(Module::AttrTrial)) return true;
#endif
#ifdef STARTUP_QUERY_TRIAL
        if (cfg.allows(Module::KidQueries)) return true;
#endif
#ifdef STARTUP_OAR_TRIAL
        if (cfg.allows(Module::OarProjects)) return true;
#endif
#ifdef STARTUP_RACE_PROBE
        if (cfg.allows(Module::RaceModelProbe)) return true;
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
        if (cfg.allows(Module::ArchivePrefetch)) return true;
#endif
#ifdef STARTUP_LIVE_WALK
        if (cfg.allows(Module::LiveWalk)) return true;
#endif
#ifdef STARTUP_MISSING_FILES
        if (cfg.allows(Module::MissingFiles)) return true;
#endif
#ifdef STARTUP_ADDRESS_LISTS
        if (cfg.allows(Module::AddressLists) && cfg.audit(Module::AddressLists)) return true;
#endif
#ifdef STARTUP_PLUGIN_MEMORY
        if (cfg.allows(Module::PluginMemory)) return true;
#endif
#ifdef STARTUP_MENU_FACES
        if (cfg.allows(Module::MenuFaces)) return true;
#endif
#ifdef STARTUP_IMAGE_TRIAL
        if (cfg.allows(Module::Images)) return true;
#endif
#ifdef STARTUP_PG_RULES
        if (cfg.allows(Module::PgRules)) return true;
#endif
#ifdef STARTUP_MODEX_CELLS
        if (cfg.allows(Module::ModexCells)) return true;
#endif
#ifdef STARTUP_OAR_NAME_SCAN
        if (cfg.allows(Module::OarNameScan)) return true;
#elif defined(STARTUP_OAR_LENGTH)
        if (cfg.allows(Module::OarStringLength)) return true;
#endif
        return cfg.allows(Module::InitWait) || cfg.allows(Module::Placement) ||
               cfg.allows(Module::SkyPatcherForms) || cfg.allows(Module::KidIndex);
    }

#ifdef STARTUP_SUITE_MODULE
    const Config& settings() noexcept;
#ifdef STARTUP_UNIVERSAL
    // SKSE sends DataLoaded to the plugins in the order in which it loaded
    // them: first the ones in the game folder, then the ones that MO2 adds.
    // A mod that came before the core has already used up its DataLoaded
    // work when the core gets the message. Its hooks go in at InputLoaded.
    bool connectsEarly() noexcept;
#else
    constexpr bool connectsEarly() noexcept { return false; }
#endif
    // The owner of a gate for DataLoaded work. Zero is Gate::firstCaller,
    // because InputLoaded does not run on the thread that loads the data.
    inline std::uint32_t dataThread() noexcept { return connectsEarly()?0:GetCurrentThreadId(); }
#ifdef STARTUP_RUNTIME_170104
    namespace text { void start(Module); void finish(); }
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
    namespace ArchivePrefetch { void start(); void cancel(); void finish(); }
#endif
#ifdef STARTUP_LIVE_WALK
    namespace LiveWalk { void start(); void inputLoaded(); void finish(); }
#endif
#ifdef STARTUP_MISSING_FILES
    namespace MissingFiles { void load(); void start(); void inputLoaded(); void finish(); bool owns(const void* function) noexcept; }
#endif
#ifdef STARTUP_STEAM_INPUT
    namespace SteamInput { void start(); void finish(); }
#endif
#ifdef STARTUP_ADDRESS_LISTS
    namespace AddressLists { void start(); void finish(); void finishAudit(); }
#endif
#ifdef STARTUP_PLUGIN_MEMORY
    namespace PluginMemory { void start(); void finish(); }
#endif
#ifdef STARTUP_MENU_FACES
    namespace MenuFaces { void start(); void finish(); }
#endif
#ifdef STARTUP_IMAGE_TRIAL
    namespace Images { void prepare(); void start(); void finish(); }
#endif
#ifdef STARTUP_PG_RULES
    namespace PgRules { void start(); void finish(); }
#endif
#ifdef STARTUP_MODEX_CELLS
    namespace ModexCells {
#ifdef STARTUP_RUNTIME_170104
        void probeText();
#endif
        void begin(); void start(); void finish();
    }
#endif
#ifdef STARTUP_OAR_NAME_SCAN
    namespace OarNameScan { void start(); void finish(); }
    namespace OarProjects { bool usesProjectHooks() noexcept; }
#elif defined(STARTUP_OAR_LENGTH)
    namespace OarStringLength { void start(); void finish(); }
#endif
#ifdef STARTUP_RACE_PROBE
    namespace RaceModelProbe { void start(); void finish(); }
#endif
#ifdef STARTUP_ENGINE_TRIAL
    namespace MasterSize { void start(); void finish(); }
    namespace GlobalLocations { void start(); void finish(); }
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
    namespace FclCompletion { void start(); void finish(); }
#endif
#ifdef STARTUP_QUERY_TRIAL
    namespace KidQueries { void start(); void finish(); }
#endif
    namespace KidIndex { void start(); void finish(); void probeText(); }
    namespace CompassWait { void start(); void finish(); }
#ifdef STARTUP_PHASE3
    namespace OarProjects { std::uintptr_t supportedImage(); void prepare(); }
#endif
#ifdef STARTUP_OAR_TRIAL
    namespace OarProjects { void start(); void finish(); }
#endif
#ifdef STARTUP_CAST_TRIAL
    namespace DynamicCastCache { void start(); void finish(); }
#endif
#ifdef STARTUP_FILE_TRIAL
    namespace PluginFiles { void start(); void input(); void finish(); }
#endif
#ifdef STARTUP_SOURCE_TRIAL
    namespace SourceLists { void start(); void finish(); }
#ifdef STARTUP_ATTR_TRIAL
    namespace AttrTrial { void start(); void finish(); }
#endif
#ifdef STARTUP_ROOT_TRIAL
    namespace RootTrial { void start(); void source() noexcept; void finish(); }
#endif
#endif
    using Message = SKSE::MessagingInterface::Message;
#ifdef STARTUP_PHASE3
    namespace WheelerPixels {
        void onEvent(Message*);
        // The two calls inside Wheeler's rasterizer that lead out of its DLL now.
        std::array<CallGraph::Redirect,2> redirects() noexcept;
    }
#endif
    namespace ActiveStartup {
        void onLoad();
        void onPostPostLoad(Message*);
        void onInputLoaded(Message*);
    }
    namespace ToolhelpFast {
        void onLoad();
        void onDataLoaded(Message*);
    }
    namespace ChildWalk {
        void onInputLoaded(Message*);
        void onDataLoaded(Message*);
        void onPostLoadGame(Message*);
    }
    namespace SkyPatcherForms {
        void onInputLoaded(Message*);
        void finish();
        void onPostLoadGame(Message*);
    }
    namespace Placement {
        void onLoad();
        void onPostPostLoad(Message*);
        void onInputLoaded(Message*);
        void onDataLoaded(Message*);
        void onMainMenu();
    }
    namespace InitWait {
        void onInputLoaded(Message*);
        void onMainMenu();
    }
    namespace D3DCache {
        void onPostLoad(Message*);
        void onPostPostLoad(Message*);
        void onInputLoaded(Message*);
        void onDataLoaded(Message*);
    }
    namespace FontCache {
        void onPostPostLoad(Message*);
        void onInputLoaded(Message*);
        void onDataLoaded(Message*);
    }
    namespace VMSync {
        void onPostPostLoad(Message*);
        void onDataLoaded(Message*);
    }
    namespace IniCache {
        void onPostPostLoad(Message*);
        void onInputLoaded(Message*);
    }
#endif
}
