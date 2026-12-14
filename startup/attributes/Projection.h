// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <atomic>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string_view>
namespace startup::projection {
// A per-process, per-information-class proof. Nothing here stores a path or
// grants a first request. Tokens refer to frozen records retained until menu.
template<std::size_t N>
struct Proof {
    static_assert(N && (N&(N-1))==0);
    std::array<std::atomic<const std::byte*>,N> table{};
    static std::size_t index(const std::byte* record) noexcept {
        auto x=reinterpret_cast<std::uintptr_t>(record)>>1;
        x^=x>>17;
        return (x^(x>>9))&(N-1);
    }
    bool confirmed(const std::byte* record) const noexcept {
        return record && table[index(record)].load(std::memory_order_acquire)==record;
    }
    void note(const std::byte* record) noexcept {
        if(record)table[index(record)].store(record,std::memory_order_release);
    }
    void forget(const std::byte* record) noexcept {
        if(record)table[index(record)].store(nullptr,std::memory_order_release);
    }
};
inline std::wstring_view path(std::wstring_view nt) noexcept {
    if(nt.size()<9 || nt.size()>263 || nt.substr(0,4)!=L"\\??\\" ||
       nt[5]!=L':' || nt[6]!=L'\\' || nt.back()==L'\\' || nt.find(L'\0')!=nt.npos)return {};
    return nt.substr(4);
}
struct Metadata {
    std::int64_t created,accessed,written,changed,eof,allocated;
    std::uint32_t attributes;
    static bool decode(const std::byte* data,std::size_t size,Metadata& out) noexcept {
        static_assert(offsetof(Metadata,attributes)==48);
        if(!data || size<60)return false;
        std::memcpy(&out,data+8,52);
        constexpr auto allowed=FILE_ATTRIBUTE_ARCHIVE|FILE_ATTRIBUTE_NORMAL|
           FILE_ATTRIBUTE_HIDDEN|FILE_ATTRIBUTE_READONLY|FILE_ATTRIBUTE_SYSTEM|
           FILE_ATTRIBUTE_NOT_CONTENT_INDEXED;
        return out.attributes && !(out.attributes&~allowed) && out.eof>=0 && out.allocated>=0;
    }
    template<class Info>
    bool same(const Info& x) const noexcept {
        if(x.CreationTime.QuadPart!=created || x.LastAccessTime.QuadPart!=accessed ||
           x.LastWriteTime.QuadPart!=written || x.ChangeTime.QuadPart!=changed ||
           x.FileAttributes!=attributes)return false;
        if constexpr(requires{ x.AllocationSize; x.EndOfFile; }){
            if(x.AllocationSize.QuadPart!=allocated || x.EndOfFile.QuadPart!=eof)return false;
        }
        return true;
    }
    template<class Info>
    void project(Info& x) const noexcept {
        x.CreationTime.QuadPart=created;
        x.LastAccessTime.QuadPart=accessed;
        x.LastWriteTime.QuadPart=written;
        x.ChangeTime.QuadPart=changed;
        x.FileAttributes=attributes;
        if constexpr(requires{ x.AllocationSize; x.EndOfFile; }){
            x.AllocationSize.QuadPart=allocated;
            x.EndOfFile.QuadPart=eof;
        }
    }
};
} // namespace startup::projection
