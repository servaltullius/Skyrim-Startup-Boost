// The score is local to a single interval. Idle cycles are not elapsed time.
#pragma once
#include <array>
#include <cstdint>
namespace startup::schedule {
using Cycles=std::uint64_t;
struct Slot {
    bool known{},available{};
    unsigned core{},performance{};
    Cycles idle{};
};
using Slots=std::array<Slot,64>;
constexpr unsigned none=64;
inline unsigned select(const Slots& slots,unsigned current){
    unsigned best=none;
    unsigned tier{};
    Cycles least{},individual{};
    for(unsigned i=0;i<slots.size();++i){
        const auto& s=slots[i];
        if(!s.known || !s.available || !s.idle)continue;
        Cycles low=s.idle;
        bool valid=true;
        for(auto& q:slots)if(q.known && q.core==s.core){
            if(!q.available){valid=false;break;}
            if(q.idle<low)low=q.idle;
        }
        if(!valid)continue;
        if(best==none || s.performance>tier || (s.performance==tier &&
            (low>least || (low==least && (s.idle>individual ||
               (s.idle==individual && i==current)))))){
            best=i;
            least=low;
            tier=s.performance;
            individual=s.idle;
        }
    }
    return best;
}
} // namespace startup::schedule
