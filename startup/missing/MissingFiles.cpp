#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/Compatibility.h"
#include "Install.h"

namespace startup::suite::MissingFiles {
    // Another module that takes over such an import must call this function in turn.
    bool owns(const void* function) noexcept {
        return function == reinterpret_cast<const void*>(&queryWide) || function == reinterpret_cast<const void*>(&query);
    }

    void start() {
        wchar_t path[MAX_PATH]{};
        const auto size = GetModuleFileNameW(nullptr, path, MAX_PATH);
        const auto last = size && size < MAX_PATH ? std::wcsrchr(path, L'\\') : nullptr;
        if (!last || !session.prepare(std::wstring(path, last + 1), settings().audit(Module::MissingFiles))) {
            compat::missing.report("game_path");
            return;
        }
        std::vector<std::wstring> others;
        if (GetModuleHandleW(L"usvfs_x64.dll")) {
            others.push_back(newFiles(std::wstring(path, last + 1) + L"Data\\"));
            if (others[0].empty()) return compat::missing.report("overwrite");
        }
        if (!install()) {
            restore();
            compat::missing.report("imports");
            return;
        }
        HMODULE self{};
        GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                           reinterpret_cast<LPCWSTR>(&session), &self);
        attachPlugins(self);
        if (!session.open(others)) {
            restore();
            compat::missing.report("changes");
            return;
        }
        const auto folder = others.empty() ? std::wstring{} : others[0].substr(others[0].rfind(L'\\') + 1);
        SKSE::log::info("MISSING_START audit={} attributes={} opens={} plugins={} watched={} new={}", int(session.audit),
            int(answers[attributes].attached), int(answers[opening].attached), asks.size(), others.size() + 1,
            SKSE::stl::utf16_to_utf8(folder).value_or(""));
    }

    void finish() {
        if (!session.close()) return;
        const auto kept = restore();
        const auto s = session.stats();
        compat::missing.finish(session.audit, s.checked, s.used + s.opens + s.asked, s.different);
        SKSE::log::info("MISSING_RESULT calls={} used={} opens={} asked={} checked={} different={} late={} listed={} names={} listing_ms={} created={} renewed={} other={} kept={}",
            s.calls, s.used, s.opens, s.asked, s.checked, s.different, s.late, s.listings, s.entries, s.microseconds / 1000, s.created, s.renewed, s.other, kept);
    }
}
