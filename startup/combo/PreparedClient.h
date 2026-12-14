#pragma once
#include "Preparation.h"
#include "OptionalStorage.h"

namespace startup::ready {
// SKSE provides the resource. Both the early and ordinary attempts run the
// same availability check as the existing optional clients.
class Client {
    Preparation<SKSE::Trampoline> slots_;
public:
    explicit Client(const char* name) : slots_(name) {}
    SKSE::Trampoline* choose(bool preparing,std::uintptr_t base,
                              std::span<const std::uint32_t> sites,
                              std::span<const std::uintptr_t> destinations,
                              std::uintptr_t key) {
        const bool local=bridge::localRange(base,sites,destinations);
        auto request=[key](SKSE::Trampoline& slot){return bridge::reserve(slot,key);};
        auto check=[&](SKSE::Trampoline& slot){
            if(slot.allocated_size() || slot.free_size()!=bridge::block)return false;
            return bridge::acceptable(base,sites,reinterpret_cast<std::uintptr_t>(slot.allocate(0)),
                                      slot.allocated_size(),slot.free_size());
        };
        if(preparing){
            slots_.prepare(base,local,request,check);
            return nullptr;
        }
        const auto selection=slots_.select(base,local,request,check);
        SKSE::log::info("STARTUPPREP1 {} {} {} {}",GetCurrentProcessId(),GetCurrentThreadId(),
                        static_cast<unsigned>(selection.phase),static_cast<unsigned>(selection.source));
        return selection.resource;
    }
};
}
