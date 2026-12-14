#pragma once
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>

namespace SKSE { class Trampoline; }
namespace startup::bridge {
// Optional accelerators must not depend on the availability of nearby SKSE
// storage. Check the entire block against every site before registration.
constexpr std::size_t block = 64;
constexpr bool acceptable(std::uintptr_t base, std::span<const std::uint32_t> sites,
                          std::uintptr_t first, std::size_t used, std::size_t left) noexcept {
    constexpr auto limit = (std::numeric_limits<std::uintptr_t>::max)();
    constexpr auto distance = (std::numeric_limits<std::int32_t>::max)();
    if (!base || sites.empty() || !first || used || left != block || first > limit-(block-1)) return false;
    const auto last=first+block-1;
    for (auto offset : sites) {
        if (!offset || offset > limit-5 || base > limit-offset-5) return false;
        const auto next=base+offset+5;
        if ((next>first && next-first>distance) || (last>next && last-next>distance)) return false;
    }
    return true;
}


// When all locations belong to a verified module and the registered SKSE
// targets are close enough, the CommonLib client can use them as-is.
// The same bounds checks and original call checks remain in effect.
constexpr bool localRange(std::uintptr_t base, std::span<const std::uint32_t> sites,
                          std::span<const std::uintptr_t> targets) noexcept {
    constexpr auto max=(std::numeric_limits<std::uintptr_t>::max)();
    constexpr auto reach=(std::numeric_limits<std::int32_t>::max)();
    if (!base || sites.empty() || (targets.size()!=1 && targets.size()!=sites.size()))return false;
    for(std::size_t i=0;i<sites.size();++i){
        const auto to=targets[targets.size()==1?0:i];
        if(!to || !sites[i] || base>max-5-sites[i])return false;
        const auto from=base+sites[i]+5;
        if(to>=from ? to-from>reach : from-to>reach)return false;
    }
    return true;
}

class LocalRoute {
    inline static thread_local LocalRoute* active_{};
    const SKSE::Trampoline* owner_;
    std::uintptr_t base_;
    std::span<const std::uint32_t> sites_;
    std::span<const std::uintptr_t> targets_;
public:
    LocalRoute(const SKSE::Trampoline& owner, std::uintptr_t base, std::span<const std::uint32_t> sites,
               std::span<const std::uintptr_t> targets) noexcept :
        owner_(&owner),base_(base),sites_(sites),targets_(targets) {
        if(!active_ && localRange(base,sites,targets))active_=this;
    }
    LocalRoute(const LocalRoute&)=delete;
    LocalRoute& operator=(const LocalRoute&)=delete;
    ~LocalRoute(){if(active_==this)active_=nullptr;}
    bool ready() const noexcept {return active_==this;}
    static bool matches(const SKSE::Trampoline* owner,std::uintptr_t site,std::uintptr_t destination) noexcept {
        const auto* a=active_;
        if(!a || owner!=a->owner_)return false;
        for(std::size_t i=0;i<a->sites_.size();++i)
            if(site==a->base_+a->sites_[i] && destination==a->targets_[a->targets_.size()==1?0:i])
                return true;
        return false;
    }
};
// Link-time guard to prevent a local route with an older CommonLib object.
bool supportsLocalRoute(const LocalRoute& route) noexcept;

// Defined only by the checked local CommonLib build. Linking an older library
// by itself cannot accidentally reintroduce a fatal allocation failure.
bool reserve(SKSE::Trampoline& bridge, std::uintptr_t anchor);
}
