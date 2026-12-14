#pragma once
#include "BlockIndex.h"
#include <array>
#include <atomic>
#include <string>

namespace startup::inflate {
// A candidate filter, never a cache key. No streams or paths are stored here.
// A false positive warms an extra entry, a miss executes the normal decoder.
class Hints {
    static constexpr U32 bits=1u<<20;
    static constexpr U32 mask=bits-1;
    static constexpr std::size_t words=bits/64;
    std::array<std::atomic<Count>,words> slots{};
    static Count signature(Bytes b,U32 size) noexcept {
        Count key=(Count(records::word(b,b.size()-4))<<32)^
            (Count(size)<<19)^Count(b.size())^(Count(records::word(b,2))<<17);
        key^=key>>30;
        key*=0xbf58476d1ce4e5b9ULL;
        key^=key>>27;
        key*=0x94d049bb133111ebULL;
        return key^(key>>31);
    }
    void set(U32 bit) noexcept { slots[bit>>6].fetch_or(Count{1}<<(bit&63),std::memory_order_relaxed); }
    bool get(U32 bit) const noexcept {
        return (slots[bit>>6].load(std::memory_order_relaxed)&(Count{1}<<(bit&63)))!=0;
    }
public:
    static constexpr std::size_t byteSize=words*8;
    void observe(Bytes b,U32 out) noexcept {
        if(!eligible(b.size(),out))return;
        const auto sig=signature(b,out);
        set(sig&mask);
        set((sig>>32)&mask);
    }
    bool operator()(Bytes b,U32 out) const noexcept {
        if(!eligible(b.size(),out))return false;
        const auto sig=signature(b,out);
        return get(sig&mask)&&get((sig>>32)&mask);
    }
    bool load(Bytes b) noexcept {
        if(b.size()!=byteSize)return false;
        for(std::size_t i=0;i<words;++i) {
            Count x{};
            std::memcpy(&x,b.data()+8*i,sizeof x);
            slots[i].store(x,std::memory_order_relaxed);
        }
        return true;
    }
    std::string hex() const {
        std::string text;
        text.reserve(2*byteSize);
        constexpr char digits[]="0123456789abcdef";
        for(auto& slot:slots) {
            auto v=slot.load(std::memory_order_relaxed);
            for(unsigned i=0;i<8;++i,v>>=8){
                text+=digits[(v>>4)&15];
                text+=digits[v&15];
            }
        }
        return text;
    }
};
} // namespace startup::inflate
