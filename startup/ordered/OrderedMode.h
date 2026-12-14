// SPDX-License-Identifier: MIT
#pragma once
#include <Windows.h>
#include <atomic>
#include "Order.h"
namespace startup::ordered {
inline Mode mode() noexcept {
    static std::atomic_flag claimed=ATOMIC_FLAG_INIT;
    if(claimed.test_and_set(std::memory_order_relaxed))return {};
    const auto saved=::GetLastError();
    const auto read=[](const wchar_t* p){
        auto f=::GetFileAttributesW(p);
        if(f==INVALID_FILE_ATTRIBUTES){
            auto error=::GetLastError();
            return error==ERROR_FILE_NOT_FOUND || error==ERROR_PATH_NOT_FOUND?0:-1;
        }
        return f&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT)?-1:1;
    };
    auto flags=choose(read(L"Data\\SKSE\\Plugins\\SkyrimStartupOrdered.fast"),
                      read(L"Data\\SKSE\\Plugins\\SkyrimStartupOrdered.audit"));
    ::SetLastError(saved);
    return flags;
}

struct Counts {
    Mode flags=mode();
    u64 total{},eligible{},indexed{},grams{},searched{},candidates{},checked{},different{},used{},scanned{};
    template<class Pointer, class Fn>
    Pointer match(const FirstSubstring<Pointer>& index, std::string_view key, Fn&& original){
        ++total;
        if(!different && index.ready() && key.size()>=3) {
            auto result=index.first(key,candidates);
            if(result){
                ++searched;
                if(flags.audit || !flags.fast || (searched%64)==1) {
                    ++checked;
                    auto expected=original();
                    if(expected!=*result)++different;
                    if(!flags.fast || different)return expected;
                }
                ++used;
                return *result;
            }
        }
        return original();
    }
};
} // namespace startup::ordered
