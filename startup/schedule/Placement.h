#pragma once
#include "Choice.h"
#include <Windows.h>
#include <bit>
#include <cstdint>

namespace startup::placement {
using Bits = std::uint64_t;
static_assert(sizeof(DWORD_PTR)==sizeof(Bits));
constexpr Bits proposal(Bits process,Bits system,Bits thread,unsigned chosen) noexcept {
    if (chosen>=64 || process!=system || thread!=process || std::popcount(process)<4) return 0;
    return process & (Bits{1}<<chosen);
}
inline Bits mask(HANDLE h) noexcept {
    GROUP_AFFINITY info{};
    return GetThreadGroupAffinity(h,&info) && info.Group==0 ? info.Mask : 0;
}
inline bool defaults(HANDLE h) noexcept {
    ULONG n{};
    return GetActiveProcessorGroupCount()==1 &&
           GetProcessDefaultCpuSets(GetCurrentProcess(),nullptr,0,&n) && !n &&
           GetThreadSelectedCpuSets(h,nullptr,0,&n) && !n;
}
struct Placement {
    Bits initial{},target{},applied{},restored{};
    unsigned error{};
    void select(HANDLE h,unsigned index,bool enabled) noexcept {
        DWORD_PTR process{},system{};
        if (!defaults(h) || !GetProcessAffinityMask(GetCurrentProcess(),&process,&system)) {
            error=1;
            return;
        }
        initial=mask(h);
        target=proposal(process,system,initial,index);
        if (!target) {error=2;return;}
        if (enabled) {
            const auto old=SetThreadAffinityMask(h,static_cast<DWORD_PTR>(target));
            if (!old) {error=3;return;}
            if (old!=initial) {
                if (mask(h)==target) SetThreadAffinityMask(h,old);
                error=4;
                return;
            }
        }
        applied=mask(h);
        if (applied!=(enabled?target:initial)) {
            if (enabled && (!applied || applied==target)) SetThreadAffinityMask(h,initial);
            error=5;
        }
    }
    void release(HANDLE h) noexcept {
        if (!applied || error || restored) return;
        if (mask(h)!=applied) {error=6;return;} // Never overwrite another component's change.
        if (applied!=initial && SetThreadAffinityMask(h,initial)!=applied) {
            error=7;
            return;
        }
        restored=mask(h);
        if (restored!=initial) error=8;
    }
};
} // namespace startup::placement
