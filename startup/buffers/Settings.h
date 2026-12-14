// SPDX-License-Identifier: MIT
#pragma once
#include <Windows.h>
#include "Groups.h"
#include <atomic>
namespace startup::groups {
template<unsigned Stage>
inline Mode current() noexcept {
    static std::atomic_flag claimed=ATOMIC_FLAG_INIT;
    if(claimed.test_and_set(std::memory_order_relaxed))return {};
    auto original=GetLastError();
    const auto read=[](const wchar_t* path){
        const auto value=::GetFileAttributesW(path);
        if(value==INVALID_FILE_ATTRIBUTES) {
            auto code=GetLastError();
            return code==ERROR_PATH_NOT_FOUND || code==ERROR_FILE_NOT_FOUND?0:-1;
        }
        return value&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)?-1:1;
    };
    auto mode=choose(read(L"Data\\SKSE\\Plugins\\SkyrimStartupGroups.fast"),
                     read(L"Data\\SKSE\\Plugins\\SkyrimStartupGroups.audit"));
    SetLastError(original);
    return mode;
}
} // namespace startup::groups
