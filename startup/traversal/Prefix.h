// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

// A prefix is deliberately *shorter* than an uncertain path. Never compare
// UTF-8 with byte-wise case folding. Unknown namespaces invalidate the cache.
namespace StartupRoots {
inline std::atomic<std::uint64_t> rebuilds{}, unknown{}, truncated{}, queries{},
    matches{}, unrelated{}, unsupported{}, candidates{}, valid{}, inactive{}, epoch{};
inline bool slash(char c) noexcept { return c=='\\' || c=='/'; }
inline char fold(char ch) noexcept { return ch>='A'&&ch<='Z'?char(ch-'A'+'a'):ch; }

enum class Kind { exact, broad, invalid };

inline Kind prefix(std::string_view text, bool file, std::string& out) {
    out.clear();
    if (text.starts_with(R"(\\?\)") || text.starts_with(R"(\??\)"))
        text.remove_prefix(4);
    if (text.size()<3 || fold(text[0])<'a' || fold(text[0])>'z' ||
        text[1]!=':' || !slash(text[2])) return Kind::invalid;
    out.push_back(fold(text[0]));
    out+=":\\";
    bool broad=false;
    for (std::size_t i=3;i<text.size();) {
        if (slash(text[i])) { ++i; continue; }
        auto start=i;
        bool opaque=false;
        for (;i<text.size() && !slash(text[i]);++i) {
            auto c=static_cast<unsigned char>(text[i]);
            if (c<32 || c==':' || c=='?' || c=='*' || c=='"' ||
                c=='<' || c=='>' || c=='|') return Kind::invalid;
            if (c>=128 || c=='~') opaque=true;
        }
        if (text[i-1]=='.' || text[i-1]==' ') return Kind::invalid;
        if (file && i==text.size()) break;
        if (opaque) broad=true;
        if (!broad) {
            for (;start<i;++start) out.push_back(fold(text[start]));
            out.push_back('\\');
        }
    }
    return broad?Kind::broad:Kind::exact;
}

// Input is sorted, prefix-free and includes the trailing separator.
// A write to a parent directory is also a possible mutation.
inline bool intersects(const std::vector<std::string>& roots, std::string_view key) {
    if (key.empty()) return true;
    auto next=std::lower_bound(roots.begin(),roots.end(),key);
    if (next!=roots.end() && next->starts_with(key)) return true;
    return next!=roots.begin() && key.starts_with(*std::prev(next));
}
inline void compact(std::vector<std::string>& v) {
    std::sort(v.begin(),v.end());
    std::size_t used=0;
    for (std::size_t i=0;i<v.size();++i) {
        if (used && v[i].starts_with(v[used-1])) continue;
        if (i!=used) v[used]=std::move(v[i]);
        ++used;
    }
    v.resize(used);
}
}
