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
inline Cycles coreIdle(const Slots& slots,unsigned index) noexcept {
    if(index>=slots.size() || !slots[index].known)return 0;
    auto low=slots[index].idle;
    for(const auto& s:slots)if(s.known && s.core==slots[index].core){
        if(!s.available)return 0;
        if(s.idle<low)low=s.idle;
    }
    return low;
}
inline unsigned loaderChoice(const Slots& earlier,const Slots& fresh,unsigned old,unsigned candidate) noexcept {
    if(old>=earlier.size() || candidate>=fresh.size())return old;
    for(unsigned i=0;i<fresh.size();++i){
        if(earlier[i].known!=fresh[i].known || earlier[i].core!=fresh[i].core ||
           earlier[i].performance!=fresh[i].performance)return old;
    }
    const auto prior=coreIdle(fresh,old),best=coreIdle(fresh,candidate);
    // Within the same sampling window require a meaningful lead on the
    // busier sibling. Near ties keep the longer-term selection.
    if(fresh[candidate].performance<fresh[old].performance || best<=prior ||
       best-prior<=best/50)return old;
    return candidate;
}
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
