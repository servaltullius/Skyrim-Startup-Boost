#pragma once

#include <Windows.h>
#include <array>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>

namespace startup::suite {
    enum class Module : std::size_t {
        ActiveStartup, ToolhelpFast, ChildWalk, SkyPatcherForms, Placement,
        InitWait, D3DCache, FontCache, VMSync, IniCache, KidIndex, CompassWait,
#ifdef STARTUP_OAR_TRIAL
        OarProjects,
#endif
#ifdef STARTUP_CAST_TRIAL
        DynamicCastCache,
#endif
#ifdef STARTUP_FILE_TRIAL
        PluginFiles,
#endif
#ifdef STARTUP_SOURCE_TRIAL
        SourceLists,
#endif
#ifdef STARTUP_PHASE3
        WheelerPixels,
#ifdef STARTUP_NEXUS_TRIAL
        DataLoader, AsyncGraphics,
#endif
#endif
#ifdef STARTUP_QUERY_TRIAL
        KidQueries,
#endif
#ifdef STARTUP_ATTR_TRIAL
        AttrTrial,
#endif
#ifdef STARTUP_ROOT_TRIAL
        RootTrial,
#endif
#ifdef STARTUP_OAR_FCL_TRIAL
        FclCompletion, OarBatch,
#endif
#ifdef STARTUP_ENGINE_TRIAL
        GlobalLocations, MasterSize,
#endif
#ifdef STARTUP_RACE_PROBE
        RaceModelProbe,
#endif
#ifdef STARTUP_ARCHIVE_TRIAL
        ArchivePrefetch,
#endif
#ifdef STARTUP_LIVE_WALK
        LiveWalk,
#endif
#ifdef STARTUP_MISSING_FILES
        MissingFiles,
#endif
#ifdef STARTUP_STEAM_INPUT
        SteamInput,
#endif
#ifdef STARTUP_ADDRESS_LISTS
        AddressLists,
#endif
#ifdef STARTUP_PLUGIN_MEMORY
        PluginMemory,
#endif
#ifdef STARTUP_MENU_FACES
        MenuFaces,
#endif
#ifdef STARTUP_IMAGE_TRIAL
        Images,
#endif
#ifdef STARTUP_PG_RULES
        PgRules,
#endif
#ifdef STARTUP_MODEX_CELLS
        ModexCells,
#endif
#ifdef STARTUP_OAR_NAME_SCAN
        OarNameScan,
#elif defined(STARTUP_OAR_LENGTH)
        OarStringLength,
#endif
        Count
    };
    inline constexpr std::string_view moduleNames[]{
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
    inline constexpr auto moduleCount = std::size(moduleNames);
    static_assert(moduleCount == static_cast<std::size_t>(Module::Count));

    struct Config {
        struct Options {
            bool enabled{true};
            bool audit{};
        };
        bool enabled{true};
        bool extended{true};
#ifdef STARTUP_ARCHIVE_TRIAL
        bool readArchivePages{};
        bool embeddedHeaders{};
#endif
#ifdef STARTUP_SCENE_REGISTRY
        bool sceneRegistry{};
#endif
#ifdef STARTUP_BETA1
        bool reuseFileAttributes{true};
        bool auditFileAttributes{};
#ifdef STARTUP_PHASE3
        bool discoverRoots{};
#endif
#endif
        std::array<Options, moduleCount> modules{};
#ifdef STARTUP_COMBO_TRIAL
        bool verifyEnd{};
#endif
#if defined(STARTUP_OAR_FCL_TRIAL) && !defined(STARTUP_BETA2)
        Config() noexcept {
#ifdef STARTUP_KID_TRIAL
            modules[static_cast<std::size_t>(Module::KidQueries)].enabled = false;
#endif
            modules[static_cast<std::size_t>(Module::FclCompletion)].enabled = false;
            modules[static_cast<std::size_t>(Module::OarBatch)].enabled = false;
#ifdef STARTUP_ENGINE_TRIAL
            modules[static_cast<std::size_t>(Module::GlobalLocations)].enabled = false;
            modules[static_cast<std::size_t>(Module::MasterSize)].enabled = false;
#endif
        }
#endif
#ifdef STARTUP_ATTR_TRIAL
        Config() noexcept { modules[static_cast<std::size_t>(Module::AttrTrial)].enabled = false; }
#endif
#ifdef STARTUP_ROOT_TRIAL
        Config() noexcept { modules[static_cast<std::size_t>(Module::RootTrial)].enabled = false; }
#endif
#if defined(STARTUP_QUERY_TRIAL) && !defined(STARTUP_OAR_FCL_TRIAL)
        // Existing, missing and unreadable INIs must keep KID's original queries.
        Config() noexcept { modules[static_cast<std::size_t>(Module::KidQueries)].enabled = false; }
#endif
#ifdef STARTUP_FILE_TRIAL
        bool mappedReads{};
#endif

#ifdef STARTUP_RACE_PROBE
        Config() noexcept {
            modules[static_cast<std::size_t>(Module::RaceModelProbe)].enabled = false;
#ifdef STARTUP_ARCHIVE_TRIAL
            modules[static_cast<std::size_t>(Module::ArchivePrefetch)].enabled = false;
#endif
#ifdef STARTUP_LIVE_WALK
            modules[static_cast<std::size_t>(Module::LiveWalk)].enabled = false;
#endif
#ifdef STARTUP_MENU_FACES
            modules[static_cast<std::size_t>(Module::MenuFaces)].enabled = false;
#endif
#ifdef STARTUP_IMAGE_TRIAL
            modules[static_cast<std::size_t>(Module::Images)].enabled = false;
#endif
#ifdef STARTUP_PG_RULES
            modules[static_cast<std::size_t>(Module::PgRules)].enabled = false;
#endif
#ifdef STARTUP_MODEX_CELLS
            modules[static_cast<std::size_t>(Module::ModexCells)].enabled = false;
#endif
#ifdef STARTUP_OAR_NAME_SCAN
            modules[static_cast<std::size_t>(Module::OarNameScan)].enabled = false;
#elif defined(STARTUP_OAR_LENGTH)
            modules[static_cast<std::size_t>(Module::OarStringLength)].enabled = false;
#endif
        }
#endif
        bool allows(Module id) const noexcept {
            return enabled && modules[static_cast<std::size_t>(id)].enabled;
        }
        bool audit(Module id) const noexcept {
            return modules[static_cast<std::size_t>(id)].audit;
        }
    };

#ifdef STARTUP_RUNTIME_170104
    // Steam 1.7.104 keeps the original path for this module. SKSE 2.3.1 refuses
    // the only supported CNO build, but CompassWait maps that DLL before SKSE decides.
    inline constexpr std::array native104{Module::CompassWait};
#endif

    inline constexpr DWORD maxIniBytes = 64 * 1024;
    enum class ReadStatus { ok, missing, tooLarge, ioError };
    struct ConfigResult {
        Config config{};
        ReadStatus status{ReadStatus::ok};
        unsigned invalidValues{};
    };

    inline std::string_view trim(std::string_view text) noexcept {
        constexpr auto space = " \t\r\n";
        const auto first = text.find_first_not_of(space);
        if (first == text.npos) return {};
        return text.substr(first, text.find_last_not_of(space) - first + 1);
    }

    inline bool equalKey(std::string_view a, std::string_view b) noexcept {
        if (a.size() != b.size()) return false;
        const auto lower = [](char c) { return c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c; };
        for (std::size_t i = 0; i < a.size(); ++i)
            if (lower(a[i]) != lower(b[i])) return false;
        return true;
    }

    inline std::optional<bool> parseBool(std::string_view value) noexcept {
        for (auto s : {"1", "true", "yes", "on"}) if (equalKey(value, s)) return true;
        for (auto s : {"0", "false", "no", "off"}) if (equalKey(value, s)) return false;
        return {};
    }

    inline ConfigResult parseConfig(std::string_view text) noexcept {
        if (text.size() > maxIniBytes) return {.status = ReadStatus::tooLarge};
        if (text.starts_with("\xEF\xBB\xBF")) text.remove_prefix(3);
        ConfigResult result;
        auto& cfg = result.config;
        bool general{};
        std::size_t section = moduleCount;
        while (!text.empty()) {
            const auto end = text.find_first_of("\r\n");
            auto line = text.substr(0, end);
            text.remove_prefix(end == text.npos ? text.size() : end + 1);
            line = trim(line.substr(0, line.find_first_of(";#")));
            if (line.empty()) continue;
            if (line.front() == '[') {
                general = false;
                section = moduleCount;
                if (line.back() != ']') continue;
                const auto name = trim(line.substr(1, line.size() - 2));
                general = equalKey(name, "General");
                for (std::size_t i = 0; i < moduleCount; ++i)
                    if (equalKey(name, moduleNames[i])) section = i;
                continue;
            }
            const auto eq = line.find('=');
            if (eq == line.npos) continue;
            const auto key = trim(line.substr(0, eq));
            bool* field{};
            if (general && equalKey(key, "Enabled")) field = &cfg.enabled;
#ifdef STARTUP_SCENE_REGISTRY
            if (general && equalKey(key, "SceneRegistry")) field = &cfg.sceneRegistry;
#endif
            if (section < moduleCount) {
                if (equalKey(key, "Enabled")) field = &cfg.modules[section].enabled;
                if (equalKey(key, "Audit")) field = &cfg.modules[section].audit;
#ifdef STARTUP_ARCHIVE_TRIAL
                if (section == static_cast<std::size_t>(Module::ArchivePrefetch)) {
                    if (equalKey(key, "ReadPages")) field = &cfg.readArchivePages;
                    if (equalKey(key, "EmbeddedHeaders")) field = &cfg.embeddedHeaders;
                }
#endif
#ifdef STARTUP_COMBO_TRIAL
                if (section == static_cast<std::size_t>(Module::OarBatch) && equalKey(key, "VerifyEnd"))
                    field = &cfg.verifyEnd;
#endif
#ifdef STARTUP_BETA1
                if (section == static_cast<std::size_t>(Module::OarProjects)) {
#ifdef STARTUP_PHASE3
                    if (equalKey(key, "DiscoverRoots")) field = &cfg.discoverRoots;
#endif
                    if (equalKey(key, "ReuseFileAttributes")) field = &cfg.reuseFileAttributes;
                    if (equalKey(key, "AuditFileAttributes")) field = &cfg.auditFileAttributes;
                }
#endif
                if (section == static_cast<std::size_t>(Module::IniCache) && equalKey(key, "Extended"))
                    field = &cfg.extended;
#ifdef STARTUP_FILE_TRIAL
                if (section == static_cast<std::size_t>(Module::PluginFiles) && equalKey(key, "MappedReads"))
                    field = &cfg.mappedReads;
#endif
            }
            if (!field) continue;
            // A malformed duplicate must not undo an earlier explicit opt-out.
            if (auto value = parseBool(trim(line.substr(eq + 1)))) *field = *value;
            else ++result.invalidValues;
        }
        return result;
    }

    inline ConfigResult readConfig(const std::filesystem::path& path) {
        const auto file = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr,
                                      OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) {
            const auto error = GetLastError();
            return {.status = error == ERROR_FILE_NOT_FOUND || error == ERROR_PATH_NOT_FOUND ?
                                  ReadStatus::missing : ReadStatus::ioError};
        }
        struct Close { HANDLE h; ~Close() { CloseHandle(h); } } close{file};
        LARGE_INTEGER size{};
        if (GetFileType(file) != FILE_TYPE_DISK || !GetFileSizeEx(file, &size) || size.QuadPart < 0)
            return {.status = ReadStatus::ioError};
        if (size.QuadPart > maxIniBytes) return {.status = ReadStatus::tooLarge};
        std::string bytes(size.LowPart, '\0');
        DWORD got{};
        if (!ReadFile(file, bytes.data(), size.LowPart, &got, nullptr) || got != size.LowPart)
            return {.status = ReadStatus::ioError};
        return parseConfig(bytes);
    }
}
