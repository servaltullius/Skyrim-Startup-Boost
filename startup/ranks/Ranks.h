// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string_view>

// Every result comes from the current, locked vector. The only memoized value
// is an integer rank, never a shared-memory pointer, path, handle or result.
namespace startup::ranks {
using Word = std::uint32_t;
inline constexpr auto relaxed=std::memory_order_relaxed;
constexpr std::size_t slots=4096;
struct Counts {
    std::uint64_t steps{},tried{},proved{},misses{};
};

struct Table {
    std::array<std::atomic<Word>,slots> ordinal{};
    static_assert(std::atomic<Word>::is_always_lock_free);
    static std::size_t hash(std::string_view name, std::size_t depth) noexcept {
        const auto n=name.size();  // a nonempty component
        const auto a=static_cast<unsigned char>(name[0]);
        const auto b=static_cast<unsigned char>(name[n>>1]);
        const auto c=static_cast<unsigned char>(name[n-1]);
        return (a*167u + b*991u + c*37u + n*53u + depth*11u) & (slots-1);
    }
    template<bool audit,class Vec,class Less>
    auto lookup(const Vec& v, std::string_view name, unsigned depth, Less less,
                Counts& counts) noexcept -> decltype(v.begin()) {
        if constexpr(audit) ++counts.steps;
        const auto n=v.size();
        if(!n || name.empty())return v.find(name);
        if(n<4)return v.find(name);
        auto& line=ordinal[hash(name,depth)];
        const auto slot=line.load(relaxed);
        const auto base=v.begin();
        if constexpr(audit) ++counts.tried;
        // Same lower_bound as the sorted vector. Re-check both sides, including
        // the predecessor on duplicate keys. A hint may come from any directory.
        if(slot<=n && (!slot || less(base[slot-1].nameKey(),name))) {
            if(slot==n) {
                if constexpr(audit) {++counts.proved; ++counts.misses;}
                return v.end();
            }
            const auto& key=base[slot].nameKey();
            if(!less(key,name)) {
                if constexpr(audit) ++counts.proved;
                if(!less(name,key))return base+slot;
                if constexpr(audit) ++counts.misses;
                return v.end();
            }
        }
        const auto it=v.lower_bound(name);
        const auto where=static_cast<std::size_t>(it-base);
        if(where<=UINT32_MAX && where!=slot) line.store(static_cast<Word>(where),relaxed);
        if(it!=v.end() && !less(name,it->nameKey()))return it;
        return v.end();
    }
};

struct State {
    Table table;
    std::atomic<unsigned> option{},fault{};
    std::atomic<std::uint64_t> calls{},checks{},wrong{},found{},parent{},steps{},tried{},proved{},misses{};
    void begin(unsigned mode) noexcept {
        if(mode==1 || mode==2)option.store(mode,std::memory_order_release);
    }
    void report(const Counts& count,bool match,bool target,bool folder) noexcept {
        if(!match){
            fault.store(1,std::memory_order_release);
            wrong.fetch_add(1,relaxed);
        }
        checks.fetch_add(1,relaxed);
        if(target)found.fetch_add(1,relaxed);
        if(folder)parent.fetch_add(1,relaxed);
        steps.fetch_add(count.steps,relaxed);
        tried.fetch_add(count.tried,relaxed);
        proved.fetch_add(count.proved,relaxed);
        misses.fetch_add(count.misses,relaxed);
    }
};
inline State run;
} // namespace startup::ranks
