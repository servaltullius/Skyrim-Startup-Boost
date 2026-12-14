// SPDX-License-Identifier: MIT
#pragma once
#include <atomic>
#include <cstdint>
#include <cstring>

namespace startup::sharedstrings {
enum class Mode:unsigned {off=0, audit=1, shared=2};
constexpr Mode choose(int a,int f) noexcept {
    return a==1 && f==0?Mode::audit:a==0 && f==1?Mode::shared:Mode::off;
}
struct Counts {
    std::uint64_t probes{}, matched{}, verified{}, different{}, direct{}, ambiguous{}, shifted{};
    void add(const Counts& b) noexcept {
        probes+=b.probes;
        matched+=b.matched;
        verified+=b.verified;
        different+=b.different;
        direct+=b.direct;
        ambiguous+=b.ambiguous;
        shifted+=b.shifted;
    }
};

// Call only while holding the same stripe lock that guards the map and chain.
// The first matching entry in the live chain defines the reference in case of
// multiple identical strings. No pointers are saved here, even on a match.
template<class Entry>
inline Entry* chain(Entry* head,std::uint32_t wide,const char* text) noexcept {
    for(auto* p=head;p;p=p->next)
        if(!(p->flags&wide) && !std::strcmp(text,p->text))return p;
    return nullptr;
}

template<class Entry,class Slots>
inline Entry* exact(const Slots& slots, Entry* head, std::uint32_t wide,
                    const char* text, std::uint32_t bucket,std::uint64_t hash,
                    bool moved,Counts& c) noexcept {
    if(moved) {
        ++c.shifted;
        ++c.direct;
        return chain(head,wide,text);
    }
    if(slots.empty())return nullptr;
    const auto mask=slots.size()-1u;
    if(mask & slots.size()) {
        ++c.direct;
        return chain(head,wide,text);
    }
    auto index=static_cast<std::size_t>(hash)&mask;
    Entry* match=nullptr;
    for(std::size_t i=0;i<slots.size();++i,index=(index+1u)&mask) {
        const auto& s=slots[index];
        if(!s.entry)return match;
        if(s.hash!=hash)continue;
        const auto bits=s.entry->flags;
        if((bits>>16)!=bucket || (bits&wide) || std::strcmp(s.entry->text,text))continue;
        if(match) {
            ++c.ambiguous;
            ++c.direct;
            return chain(head,wide,text);
        }
        match=s.entry;
    }
    ++c.direct;
    return chain(head,wide,text);
}

template<class Entry,class Slots,class Baseline>
inline Entry* lookup(Mode mode, const Slots& slots, Entry* head, std::uint32_t wide,
                     const char* text,std::uint32_t bucket,std::uint64_t folded,bool moved,
                     Counts& c,std::atomic<bool>& stopped,Baseline&& previous) {
    if(mode==Mode::off)return previous();
    ++c.probes;
    const bool run=!stopped.load(std::memory_order_acquire);
    Entry* hit=nullptr;
    if(run)hit=exact(slots,head,wide,text,bucket,folded,moved,c);
    else {
        ++c.direct;
        hit=chain(head,wide,text);
    }
    if(mode==Mode::audit || c.probes<=128 || (c.probes&63u)==0) {
        ++c.verified;
        auto* ref=chain(head,wide,text);
        auto* original=mode==Mode::audit?previous():ref;
        if(hit!=ref || hit!=original) {
            ++c.different;
            stopped.store(true,std::memory_order_release);
        }
        hit=original;
    }
    if(hit)++c.matched;
    return hit;
}
} // namespace startup::sharedstrings
