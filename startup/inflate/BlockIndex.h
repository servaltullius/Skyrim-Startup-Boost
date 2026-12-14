#pragma once
#include "../records/RecordReader.h"
#include <algorithm>
#include <bit>
#include <cstdint>
#include <memory>
#include <span>
#include <vector>

// A process-local, read-only dictionary for complete zlib streams found in
// TES4 records. No file identity, FormID, hash or checksum is an acceptance key.
// A cached output is usable only with the same source bytes and exact capacity.
namespace startup::inflate {
using records::Bytes;
using records::U32;
using Count=std::uint64_t;

constexpr U32 maximum=4u<<20;
constexpr U32 minimum=256;
constexpr bool eligible(std::size_t n,std::size_t out) noexcept {
    return n>=8 && n<=maximum && out>=minimum && out<=maximum;
}

struct Summary {
    Count candidates{},expanded{},duplicates{},ignored{},invalid{},limited{},input{},output{},slabs{};
};

class Index {
    struct Item {
        const unsigned char* data;
        U32 in,out,link;
    };
    static constexpr U32 slab=4u<<20;
    static constexpr U32 maxItems=1u<<19;
    static constexpr U32 maxChain=12;
    std::vector<U32> heads;
    std::vector<Item> rows;
    std::vector<std::unique_ptr<unsigned char[]>> pool;
    U32 remaining{};
    unsigned char* next{};
    Count limit;
    Summary stats;
    U32 select(Bytes b,U32 capacity) const noexcept {
        // A compact bucket hint. Retain the full original for collision checks.
        auto x=records::word(b,b.size()-4)^std::rotl(static_cast<U32>(b.size()),21)^capacity;
        x^=std::rotl(records::word(b,2),9);
        x^=x>>16;
        x*=0x7feb352dU;
        x^=x>>15;
        return x&static_cast<U32>(heads.size()-1);
    }
    const unsigned char* locate(U32 bucket,Bytes b,U32 size,U32& count) const noexcept {
        for(U32 at=heads[bucket];at;){
            const auto& item=rows[at-1];
            ++count;
            if(item.in==b.size() && item.out==size && std::memcmp(item.data,b.data(),b.size())==0)
                return item.data+item.in;
            at=item.link;
        }
        return nullptr;
    }
public:
    explicit Index(Count budget, unsigned bits=19):heads(std::size_t{1}<<std::min(bits,20u)),limit(budget){}
    Index(const Index&)=delete;
    Index& operator=(const Index&)=delete;
    Summary summary() const noexcept {return stats;}
    const unsigned char* match(Bytes b,U32 size) const noexcept {
        if(!eligible(b.size(),size))return nullptr;
        U32 examined{};
        return locate(select(b,size),b,size,examined);
    }
    void add(Bytes b,U32 want) {
        ++stats.candidates;
        if(!eligible(b.size(),want)) {++stats.ignored;return;}
        const auto bucket=select(b,want);
        U32 examined{};
        if(locate(bucket,b,want,examined)){++stats.duplicates;return;}
        if(examined>=maxChain || rows.size()>=maxItems){++stats.limited;return;}
        const auto n=static_cast<U32>(b.size());
        const auto need=n+want;
        if(need>remaining) {
            const auto size=std::max(slab,need);
            if(stats.slabs+size>limit){++stats.limited;return;}
            pool.push_back(std::make_unique_for_overwrite<unsigned char[]>(size));
            next=pool.back().get();
            remaining=size;
            stats.slabs+=size;
        }
        // Make a private snapshot first. Decode from that same snapshot.
        std::memcpy(next,b.data(),n);
        uLong input=n;
        uLongf output=want;
        if(::uncompress2(next+n,&output,next,&input)!=Z_OK || output!=want || input!=n) {
            ++stats.invalid;
            return;
        }
        rows.push_back({next,n,want,heads[bucket]});
        heads[bucket]=static_cast<U32>(rows.size());
        next+=need;
        remaining-=need;
        ++stats.expanded;
        stats.input+=n;
        stats.output+=want;
    }

    template<class Stop>
    bool append(Bytes file,const Stop& stop) {
        return append(file,stop,[](Bytes,U32){return true;});
    }
    template<class Stop,class Select>
    bool append(Bytes file,const Stop& stop,const Select& selected) {
        records::Totals seen{};
        // Validate the file layout before accepting any of its blocks.
        if(!records::scan(file,[](const records::Record&){return true;},seen) || stop())return false;
        records::Totals totals{};
        return records::scan(file,[this,&stop,&selected](const records::Record& r){
            if(!(r.flags&0x40000))return true;
            if(stop())return false;
            if(r.bytes.size()<4){++stats.candidates;++stats.invalid;return true;}
            const auto src=r.bytes.subspan(4);
            const auto want=records::word(r.bytes,0);
            if(selected(src,want))add(src,want);
            return true;
        },totals);
    }
};
} // namespace startup::inflate
