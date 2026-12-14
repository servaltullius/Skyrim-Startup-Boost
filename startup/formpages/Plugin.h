// SPDX-License-Identifier: MIT
#pragma once

#include "Index.h"
#include "Original.h"
#include <Windows.h>
#include <chrono>

// This unit has no engine-specific offsets. It lives inside the public
// Engine Fixes project, whose existing cache callbacks own all entry points.
namespace startup::formpages::plugin {
using Store = Original<RE::TESForm>;
using Table = Index<RE::TESForm,Store>;
inline Store original;
inline bool enabled = false;

inline Mode requested() noexcept {
    const DWORD prior=::GetLastError();
    auto probe=[](const wchar_t* p) {
        auto attr=::GetFileAttributesW(p);
        if (attr==INVALID_FILE_ATTRIBUTES) {
            auto error=::GetLastError();
            return error==ERROR_FILE_NOT_FOUND || error==ERROR_PATH_NOT_FOUND ? 0 : -1;
        }
        return (attr & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) ? -1 : 1;
    };
    auto a=probe(L"Data\\SKSE\\Plugins\\SkyrimStartupFormPages.audit");
    auto b=probe(L"Data\\SKSE\\Plugins\\SkyrimStartupFormPages.fast");
    ::SetLastError(prior);
    return a==1 && b==0 ? Mode::audit : a==0 && b==1 ? Mode::accelerated : Mode::reference;
}

inline Table& cache() {
    static Table instance(original, requested());
    return instance;
}

inline void start() {
    auto& table=cache();
    enabled=true;
    logger::info("StartupFormPages1 start {} {} {}"sv,
                 ::GetCurrentProcessId(),unsigned(table.mode()),Table::defaultCap);
}

inline void report(const char* stage) {
    if (!enabled) return;
    auto& table=cache();
    auto r=table.snapshot();
    logger::info("StartupFormPages1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}"sv,
                 stage, ::GetCurrentProcessId(), ::GetCurrentThreadId(), unsigned(table.mode()),
                 r.reads, r.hits, r.primes, r.updates, r.replacements, r.erases, r.removed,
                 r.compared, r.different, r.spilled, r.resets,
                 r.pages, r.branches, r.allocated, r.cap);
}
}
