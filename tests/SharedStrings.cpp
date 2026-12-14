// SPDX-License-Identifier: MIT
#include "../startup/sharedstrings/ExactIndex.h"
#include <array>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <thread>
#include <vector>

namespace ss=startup::sharedstrings;
static void ensure(bool ok){if(!ok)std::abort();}
struct Entry {
    Entry* next{};
    std::uint32_t flags{};
    const char* text{};
};
struct Slot {
    std::uint64_t hash{};
    Entry* entry{};
};
constexpr auto wide=0x8000u;
constexpr auto bucket=0x0411u;
constexpr auto flags=(bucket<<16)+3u;
constexpr auto hash=0xaac00107ull;

static void cases(){
    using M=ss::Mode;
    for(int a=-1;a<=2;++a)for(int b=-1;b<=2;++b){
        const auto x=ss::choose(a,b);
        ensure(x==(a==1&&b==0?M::audit:a==0&&b==1?M::shared:M::off));
    }
    // Collisions include a different bucket, a wide entry, and spelling variants.
    Entry lower{nullptr,flags,"rose"};
    Entry folded{&lower,flags,"ROSE"};
    Entry cap{&folded,flags,"Rose"};
    Entry foreign{nullptr,flags+(32u<<16),"Rose"};
    Entry other{&cap,flags,"R"};
    Entry skip{&other,flags|wide,nullptr};
    std::array<Slot,8> a{};
    a[7]={hash,&foreign};
    a[0]={hash,&skip};
    a[1]={hash,&other};
    a[2]={hash,&lower};
    a[3]={hash,&folded};
    a[4]={hash,&cap};
    std::atomic<bool> blocked{};
    ss::Counts c{};
    int fallback=0;
    auto find=[&](auto mode,Entry* first,const char* text,bool moved=false){
        return ss::lookup(mode,a,first,wide,text,bucket,hash,moved,c,blocked,[&]{
            ++fallback;
            return ss::chain(first,wide,text);
        });
    };
    ensure(find(M::off,&skip,"rose")==&lower && fallback==1 && !c.probes);
    ensure(find(M::audit,&skip,"rose")==&lower && fallback==2 && c.verified==1);
    ensure(find(M::shared,&skip,"Rose")==&cap);
    ensure(find(M::shared,&skip,"ROSE")==&folded);
    ensure(find(M::shared,&skip,"Rose0")==nullptr);
    ensure(!c.different && fallback==2);
    Entry prior{&skip,flags,"Rose"};
    ensure(find(M::shared,&prior,"Rose",true)==&prior && c.shifted==1);
    a[5]={hash,&prior};
    ensure(find(M::shared,&prior,"Rose")==&prior && c.ambiguous==1);
    a[5]={};
    ensure(find(M::audit,&prior,"Rose")==&prior && c.different==1 && blocked);
    auto direct=c.direct;
    ensure(find(M::shared,&prior,"Rose")==&prior && c.direct==direct+1);
    std::array<Slot,3> uneven{};
    ensure(ss::exact(uneven,&skip,wide,"Rose",bucket,hash,false,c)==&cap);
    std::array<Slot,4> full{};
    full.fill({hash,&lower});
    ensure(ss::exact(full,&skip,wide,"R",bucket,hash,false,c)==&other);
    // One lock per stripe in the module. This simulation has one owning reader
    // per independent table and uses immutable data for each query.
    blocked=false;
    c={};
    for(unsigned j=0;j<50000;++j){
        auto* root=j&1?&prior:&skip;
        a[5]=j&1?Slot{hash,&prior}:Slot{};
        for(auto* text:{"Rose","rose","RoSe","R","ROSE","Ros","r","rose longer"}){
            auto* expected=ss::chain(root,wide,text);
            ensure(find(M::shared,root,text)==expected);
        }
    }
    ensure(!blocked && !c.different && c.probes==400000 && c.verified==6376 &&
           c.matched==200000 && c.ambiguous==25000);
}
int main(){
    std::vector<std::thread> threads;
    for(int i=0;i<8;++i)threads.emplace_back(cases);
    for(auto& t:threads)t.join();
    std::cout<<"PASS 8 independent stripes, 3200000 comparisons, 200000 duplicate keys\n";
}
