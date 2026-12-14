#pragma once
#include <cstdint>
#include <mutex>
#include <utility>

namespace startup::ready {
enum class Phase : unsigned { none, local, held, failed, invalid };
enum class Using : unsigned { native, local, early, regular };

// Only reserve private, plugin-owned resources in the early event. No game
// registration or UI changes until the normal event revalidates its inputs.
// An unusable reservation must never consume the original on-demand slot.
template<class Resource>
class Preparation {
    Resource first_;
    Resource regular_;
    std::mutex lock_;
    std::uintptr_t owner_{};
    Phase phase_{};
    bool consumed_{};
public:
    struct Choice {
        Resource* resource;
        Phase phase;
        Using source;
    };
    explicit Preparation(const char* name) : first_(name), regular_(name) {}
    Preparation(const Preparation&) = delete;
    Preparation& operator=(const Preparation&) = delete;

    template<class Request, class Verify>
    Phase prepare(std::uintptr_t owner,bool local,Request&& request,Verify&& verify) {
        std::scoped_lock guard(lock_);
        if(consumed_ || !owner || phase_!=Phase::none)return phase_;
        if(local)return phase_=Phase::local;
        phase_=Phase::failed;
        if(!request(first_))return phase_;
        phase_=Phase::invalid;
        if(!verify(first_))return phase_;
        owner_=owner;
        return phase_=Phase::held;
    }

    template<class Request,class Verify>
    Choice select(std::uintptr_t owner,bool local,Request&& request,Verify&& verify) {
        std::scoped_lock guard(lock_);
        const Choice skip{nullptr,phase_,Using::native};
        if(!owner || consumed_)return skip;
        consumed_=true;
        if(local)return {&regular_,phase_,Using::local};
        if(phase_==Phase::held && owner==owner_ && verify(first_))return {&first_,phase_,Using::early};
        if(request(regular_) && verify(regular_))return {&regular_,phase_,Using::regular};
        return skip;
    }
};
}
