// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <windows.h>
#include <array>
#include <cstdint>
#include <string_view>

namespace startup::context {

inline bool sameLeaf(std::wstring_view path, std::wstring_view expected) noexcept {
    const auto split=path.find_last_of(L"\\/");
    if (split!=path.npos) path.remove_prefix(split+1);
    if (path.size()!=expected.size()) return false;
    for (size_t i=0;i<path.size();++i) {
        auto c=path[i];
        if (c>=L'A' && c<=L'Z') c+=32;
        if (c!=expected[i]) return false;
    }
    return true;
}

inline bool enabledFor(std::wstring_view exe, std::wstring_view dll, DWORD attributes) noexcept {
    return !exe.empty() && sameLeaf(exe,L"skyrimse.exe") &&
           dll.find_last_of(L"\\/")!=dll.npos && sameLeaf(dll,L"usvfs_x64.dll") &&
           attributes!=INVALID_FILE_ATTRIBUTES &&
           !(attributes&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT));
}

// Only an explicit selector in the local portable MO2 instance can enable the
// experiment. Check it while constructing the first context, before publication.
// Current directory, virtual overlays and the state of another process are ignored.
inline bool requested(HMODULE module) noexcept {
    if (!module) return false;
    std::array<wchar_t,1024> image{},library{};
    const auto a=::GetModuleFileNameW(nullptr,image.data(),static_cast<DWORD>(image.size()));
    if (!a || a>=image.size() || !sameLeaf({image.data(),a},L"skyrimse.exe")) return false;
    const auto b=::GetModuleFileNameW(module,library.data(),static_cast<DWORD>(library.size()));
    if (!b || b>=library.size()) return false;
    const std::wstring_view dll(library.data(),b);
    auto separator=dll.find_last_of(L"\\/");
    if (separator==dll.npos || !sameLeaf(dll,L"usvfs_x64.dll"))return false;
    constexpr std::wstring_view tag=L"overwrite\\SKSE\\Plugins\\SkyrimStartupContext.fast";
    if (separator+1+tag.size()>=library.size())return false;
    std::array<wchar_t,1024> path{};
    dll.copy(path.data(),separator+1);
    tag.copy(path.data()+separator+1,tag.size());
    return enabledFor({image.data(),a},dll,::GetFileAttributesW(path.data()));
}

struct Snapshot {
    std::uint64_t reads{},writes{},leaves{};
    std::uint32_t depth{},peak{};
};

class Gate {
    CRITICAL_SECTION local_{};
    Snapshot stats_{};
    const bool wanted_;
    const bool active_;
public:
    static constexpr DWORD spin=64;
    explicit Gate(bool select,DWORD count=spin) noexcept :
        wanted_(select),
        active_(select && ::InitializeCriticalSectionEx(&local_,count,0)!=FALSE) {}
    Gate(const Gate&)=delete;
    Gate& operator=(const Gate&)=delete;
    ~Gate(){if(active_)::DeleteCriticalSection(&local_);}
    bool active() const noexcept{return active_;}
    bool wanted() const noexcept{return wanted_;}

    template<class M> void enter(M& previous,bool write) {
        if (!active_) {previous.wait(200);return;}
        const DWORD saved=::GetLastError();
        ::EnterCriticalSection(&local_);
        if(write)++stats_.writes; else ++stats_.reads;
        if(++stats_.depth>stats_.peak)stats_.peak=stats_.depth;
        ::SetLastError(saved);
    }
    template<class M> void leave(M& previous) {
        if (!active_) {previous.signal();return;}
        const DWORD saved=::GetLastError();
        --stats_.depth;
        ++stats_.leaves;
        ::LeaveCriticalSection(&local_);
        ::SetLastError(saved);
    }
    Snapshot snapshot() noexcept {
        if (!active_)return {};
        const DWORD saved=::GetLastError();
        ::EnterCriticalSection(&local_);
        auto copy=stats_;
        ::LeaveCriticalSection(&local_);
        ::SetLastError(saved);
        return copy;
    }
};

// There is one context singleton in this DLL. Never choose during a file request,
// never switch while a previous user might still hold the older lock.
inline Gate& choice(HMODULE module=nullptr) noexcept {
    static Gate session(requested(module));
    return session;
}
inline void initialize(HMODULE module) noexcept {
    const DWORD saved=::GetLastError();
    (void)choice(module);
    ::SetLastError(saved);
}
} // namespace startup::context
