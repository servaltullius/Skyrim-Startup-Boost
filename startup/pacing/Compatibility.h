#pragma once
#include <cstdint>
#include <limits>
namespace startup::pacing {
// CommonLib's reference point is the end of the CALL, not the base of
// the containing module. Check a new, still-empty SKSE trampoline before
// attempting to register the callback. No recycled or partial allocation.
constexpr bool compatible(std::uintptr_t next,std::uintptr_t slot,
                          std::size_t allocated,std::size_t available) noexcept {
    constexpr auto limit=static_cast<std::uintptr_t>(std::numeric_limits<std::int32_t>::max());
    if(!next || !slot || allocated || available<sizeof(std::uintptr_t))return false;
    return (slot>next ? slot-next : next-slot)<=limit;
}
} // namespace startup::pacing
