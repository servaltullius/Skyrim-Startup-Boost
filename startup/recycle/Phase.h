// SPDX-License-Identifier: MIT
#pragma once
#include "Scope.h"
#include <Windows.h>
#include <chrono>
#include <utility>

namespace startup::reuse {
inline Run mode() noexcept {
    DWORD prior=GetLastError();
    auto marker=[](const wchar_t* path)noexcept{
        DWORD attr=::GetFileAttributesW(path);
        if(attr==INVALID_FILE_ATTRIBUTES) {
            auto e=GetLastError();
            return e==ERROR_FILE_NOT_FOUND||e==ERROR_PATH_NOT_FOUND?0:-1;
        }
        return attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)?-1:1;
    };
    auto a=marker(L"Data\\SKSE\\Plugins\\SkyrimStartupReuse.audit");
    auto b=marker(L"Data\\SKSE\\Plugins\\SkyrimStartupReuse.fast");
    SetLastError(prior);
    return a==1&&b==0 ? Run::measure : a==0&&b==1 ? Run::reuse : Run::off;
}
template<class F,class Report> void phase(const char* label,F&& f,Report&& record) {
    const auto run=mode();
    using Clock=std::chrono::steady_clock;
    auto before=Clock::now();
    Scope scope(run);
    std::forward<F>(f)();
    const auto prior=GetLastError();
    auto stats=scope.stop();
    const auto us=std::chrono::duration_cast<std::chrono::microseconds>(Clock::now()-before).count();
    try {
        std::forward<Report>(record)(label,::GetCurrentProcessId(),::GetCurrentThreadId(),static_cast<unsigned>(run),
              static_cast<unsigned>(stats.active),stats.requests,stats.eligible,stats.offered,stats.caught,
              stats.possible,stats.reused,stats.checked,stats.rejected,stats.unsized,stats.peak,
              stats.drained,stats.released,us);
    } catch(...) {}
    SetLastError(prior);
}
} // namespace startup::reuse
