#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/Compatibility.h"
#include "Install.h"

namespace startup::suite::MissingFiles {
    // Another module that takes over such an import must call this function in turn.
    bool owns(const void* function) noexcept {
        return function == reinterpret_cast<const void*>(&queryWide) || function == reinterpret_cast<const void*>(&query);
    }

    namespace {
        std::vector<std::wstring> others;  // The folders of the changes, without the game's own.
        const char* failed{"game_path"};
        // Looks where the files of Data are. Null, or why that does not work here.
        const char* prepare() {
            wchar_t path[MAX_PATH]{};
            const auto size = GetModuleFileNameW(nullptr, path, MAX_PATH);
            const auto last = size && size < MAX_PATH ? std::wcsrchr(path, L'\\') : nullptr;
            if (!last || !session.prepare(std::wstring(path, last + 1), settings().audit(Module::MissingFiles))) return "game_path";
            if (GetModuleHandleW(L"usvfs_x64.dll")) {
                others.push_back(newFiles(std::wstring(path, last + 1) + L"Data\\"));
                if (others[0].empty()) return "overwrite";
            }
            return nullptr;
        }
        HMODULE self() noexcept {
            HMODULE image{};
            GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                               reinterpret_cast<LPCWSTR>(&session), &image);
            return image;
        }
    }

    // SKSE loads the plugins one after the other, and some of them list Data at once.
    void load() {
        failed = prepare();
        if (failed) return;
        // With MO2 the list needs to know of changes in the mods.
        const auto mods = others.empty() ? std::wstring{} : modsOf(&session, others[0]);
        const bool shared = (others.empty() || !mods.empty()) && session.share(others, mods);
        bool notified{};
        if (shared) {
            searches.begin();
            for (const auto plugin : loadedPlugins(self())) {
                wchar_t name[MAX_PATH];
                searchesOf(plugin, {name, K32GetModuleBaseNameW(GetCurrentProcess(), plugin, name, MAX_PATH)});
            }
            notified = ImageNotice::subscribe(&pluginLoaded);
        }
        SKSE::log::info("DATA_LIST_START audit={} shared={} watched={} mods={} plugins={} notified={}", int(session.audit), int(shared),
            others.size() + 1 + !mods.empty(), SKSE::stl::utf16_to_utf8(mods.substr(mods.rfind(L'\\') + 1)).value_or(""), searches.size(), int(notified));
    }

    // Every plugin is loaded. The game asks for the files that are absent from now on.
    void start() {
        if (!failed) failed = begin(self(), others);
        if (failed) return compat::missing.report(failed);
        const auto folder = others.empty() ? std::wstring{} : others[0].substr(others[0].rfind(L'\\') + 1);
        SKSE::log::info("MISSING_START audit={} attributes={} opens={} plugins={} watched={} new={}", int(session.audit),
            int(answers[attributes].attached), int(answers[opening].attached), asks.size(), others.size() + 1,
            SKSE::stl::utf16_to_utf8(folder).value_or(""));
    }

    // LiveWalk has given the game's search back. The game lists Data three times from now on.
    void inputLoaded() {
        if (!failed) SKSE::log::info("DATA_LIST_GAME attached={}", int(searches.add(GetModuleHandleW(nullptr), true)));
    }

    void finish() {
        if (!session.close()) return;
        const auto kept = restore();
        const auto s = session.stats();
        const auto list = session.listStats();
        compat::missing.finish(session.audit, s.checked + list.checked, s.used + s.opens + s.asked + list.used + list.game, s.different + list.different);
        // The conversion also fails for an empty name.
        const auto text = [](const std::wstring& name) { return name.empty() ? std::string{} : SKSE::stl::utf16_to_utf8(name).value_or("?"); };
        SKSE::log::info("DATA_LIST_RESULT names={} used={} game={} checked={} different={} late={} reads={} renewed={} listing_ms={} idle={} changed=\"{}\" ended=\"{}\"",
            list.names, list.used, list.game, list.checked, list.different, list.late, list.reads, list.renewed, list.microseconds / 1000, int(session.idle),
            text(list.changed), text(list.cause));
        SKSE::log::info("MISSING_RESULT calls={} used={} opens={} asked={} checked={} different={} late={} listed={} names={} listing_ms={} created={} renewed={} other={} kept={}",
            s.calls, s.used, s.opens, s.asked, s.checked, s.different, s.late, s.listings, s.entries, s.microseconds / 1000, s.created, s.renewed, s.other, kept);
    }
}
