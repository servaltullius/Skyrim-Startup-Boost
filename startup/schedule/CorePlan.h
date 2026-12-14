#pragma once
#include "Choice.h"
#include <bit>
#include <array>
#include <cstdint>

namespace startup::schedule {
struct CorePlan {
    std::uint64_t primary{},others{};
    unsigned cores{},room{};
    constexpr explicit operator bool() const noexcept{return primary && others;}
};

// Only compare on a homogeneous, unreserved, single group of physical cores
// with paired hardware threads. Do not assume adjacent logical processor IDs.
constexpr CorePlan complement(const Slots& slots, std::uint64_t allowed, unsigned chosen) noexcept {
    if(chosen>=slots.size() || !(allowed&(1ull<<chosen)))return {};
    std::array<unsigned,64> counts{};
    CorePlan result;
    for(unsigned i=0;i<slots.size();++i){
        const Slot& s=slots[i];
        if(bool(allowed&(1ull<<i))!=s.known)return {};
        if(!s.known)continue;
        if(!s.available || s.core>=64 || s.performance!=slots[chosen].performance)return {};
        if(!counts[s.core]++)++result.cores;
        if(s.core==slots[chosen].core)result.primary|=1ull<<i;
        else result.others|=1ull<<i;
    }
    for(unsigned n:counts)if(n && n!=2)return {};
    result.room=std::popcount(result.others);
    if(result.cores<6 || std::popcount(result.primary)!=2)return {};
    return result;
}
}
