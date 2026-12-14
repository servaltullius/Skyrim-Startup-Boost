#pragma once
#include <chrono>
#include <windows.h>

namespace startup {
    enum class Mode { original=0, review=1, fast=2 };
    inline Mode get_mode() {
        const auto file = [](const wchar_t* name) {
            const auto flags = GetFileAttributesW(name);
            return flags != INVALID_FILE_ATTRIBUTES && !(flags & FILE_ATTRIBUTE_DIRECTORY);
        };
        const bool review = file(L"Data\\SKSE\\Plugins\\SkyrimStartupResources.audit");
        const bool fast = file(L"Data\\SKSE\\Plugins\\SkyrimStartupResources.fast");
        if (fast == review) return Mode::original;
        return review ? Mode::review : Mode::fast;
    }
    using Clock = std::chrono::steady_clock;
    inline auto microseconds(Clock::time_point begin) {
        return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-begin).count();
    }
}
