// SPDX-License-Identifier: MIT
#pragma once
#include <new>
#include <type_traits>
#include <cstdint>
#include <optional>
#include <array>
#include <utility>
#include <vector>
#include <unordered_set>

namespace startup::groups {
struct Stats {
    std::uint64_t inserts{},growth{},oldElements{},extraSlots{},moves{},shortChecks{},spills{};
};
struct Mode {
    bool fast{},check{};
};
inline constexpr Mode choose(int use,int check) noexcept {
    return use<0 || check<0 ? Mode{} : Mode{use==1,check==1};
}

// The last use of each temporary can move. When a file has many records, reserve
// in larger steps. The first and second entries still take only one slot each.
// The number of extra slots charged to a batch is bounded. Accounting never
// subtracts freed capacity, and the explicit reservations have a fixed budget.
template<class T,class Item>
inline void append(std::vector<T>& dest, Item&& incoming,bool fast,Stats& stats) {
    const auto n=dest.size();
    ++stats.inserts;
    if(n==dest.capacity()) {
        ++stats.growth;
        stats.oldElements+=n;
        constexpr std::size_t extraLimit=(48u<<20)/sizeof(T);
        if(fast && n>=2 && n<=dest.max_size()/2 && n<=extraLimit-stats.extraSlots) {
            const auto extra=n==2?std::size_t{4}:n;
            if(extra<=extraLimit-stats.extraSlots && extra<=dest.max_size()-n) {
                try {
                    dest.reserve(n+extra);
                    stats.extraSlots+=extra;
                } catch(const std::bad_alloc&) {
                    // The normal append can request less memory.
                }
            }
        }
    }
    if(fast) {
        if constexpr(std::is_rvalue_reference_v<Item&&>)++stats.moves;
        dest.push_back(std::forward<Item>(incoming));
    } else {
        dest.push_back(incoming);
    }
}

// This is a membership test, never an iteration order. The overflow set is
// allocated on the (N+1)th distinct pointer, not the (N+1)th call.
template<class Pointer,std::size_t N=8>
class Seen {
    static_assert(std::is_pointer_v<Pointer> && N>0);
    std::array<Pointer,N> keys{};
    std::optional<std::unordered_set<Pointer>> other;
    std::size_t size{};
public:
    explicit Seen(bool fast) { if(!fast)other.emplace(); }
    bool add(Pointer item,Stats& stats) {
        if(other)return other->insert(item).second;
        ++stats.shortChecks;
        for(std::size_t i=0;i<size;++i)if(keys[i]==item)return false;
        if(size<N) {
            keys[size++]=item;
            return true;
        }
        other.emplace(keys.begin(),keys.end());
        ++stats.spills;
        return other->insert(item).second;
    }
};
} // namespace startup::groups
