// SPDX-License-Identifier: MIT
#include "../startup/formpages/Index.h"
#include "../startup/formpages/Original.h"
#include <atomic>
#include <array>
#include <barrier>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <unordered_map>
#include <vector>

using namespace startup::formpages;
using Key = std::uint32_t;
using Obj = std::uint32_t;
using Legacy = Original<Obj>;
using Table = Index<Obj, Legacy>;
using Clock = std::chrono::steady_clock;
#define NEED(Expr) do { if (!(Expr)) { std::fprintf(stderr, "failed line %d\n",__LINE__); std::abort(); } } while (false)

static std::array<Obj,4096> objects;
static auto noop = [](bool) {};
static Key next(Key& x) {
    x ^= x<<13; x ^= x>>17; x ^= x<<5;
    return x;
}

void sequence(Mode mode,std::size_t cap) {
    auto old = std::make_unique<Legacy>();
    auto table = std::make_unique<Table>(*old, mode, cap);
    auto& cache = *table;
    const Key ids[] = {0,1,0xFE000001,0xFEFFF001,0xFE001FFF,0x0000ffff,0x10000,
                       0x00ffffff,0x01000000,0xff000000,0xffffffff};
    for (Key k:ids) {
        NEED(!cache.find(k));
        cache.erase(k);
        cache.prime(k,nullptr);
        NEED(!cache.find(k));
    }
    NEED(!cache.snapshot().allocated);
    for (std::size_t i=0; i<std::size(ids); ++i) {
        cache.publish(ids[i],&objects[i],[](bool replaced){NEED(!replaced);});
        cache.prime(ids[i],&objects[i+100]);
    }
    for (std::size_t i=0; i<std::size(ids); ++i) {
        NEED(cache.find(ids[i])==&objects[i]);
        cache.publish(ids[i],nullptr,[](bool){NEED(false);});
        cache.publish(ids[i],&objects[i+100],[](bool replaced){NEED(replaced);});
        NEED(cache.find(ids[i])==&objects[i+100]);
        cache.erase(ids[i]);
        NEED(!cache.find(ids[i]));
    }
    cache.clear();
    NEED(!cache.snapshot().allocated);
    Key rng = 122591;
    std::unordered_map<Key,Obj*> model;
    constexpr std::size_t n=240000;
    for (std::size_t i=0; i<n; ++i) {
        Key k=next(rng);
        switch(i%4) {
        case 0: k=(k&0x1fff)|0xfe000000u; break;
        case 1: k=(k&0x1ffff)|0xff000000u; break;
        case 2: k=(k&0xff00ffff); break;
        }
        Obj* v=&objects[next(rng)%objects.size()];
        auto op=next(rng)&3;
        auto it=model.find(k);
        bool present=it!=model.end();
        if(op==0) {
            cache.prime(k,v);
            model.try_emplace(k,v);
        } else if(op==1) {
            bool called=false;
            cache.publish(k,v,[&](bool replaced){ NEED(!called && present==replaced);called=true; });
            NEED(called);
            model[k]=v;
        } else if(op==2) {
            cache.erase(k);
            model.erase(k);
        }
        auto p=model.find(k);
        NEED(cache.find(k)==(p==model.end()?nullptr:p->second));
    }
    for (auto [k,v]:model) NEED(cache.find(k)==v);
    auto s=cache.snapshot();
    NEED(s.allocated<=cap && s.allocated==2048*(s.pages+s.branches));
    NEED(!s.different);
    if(mode==Mode::audit)NEED(s.compared+s.spilled==s.reads+s.primes+s.erases+s.updates);
    if(mode==Mode::accelerated) NEED(!s.compared);
    if(mode!=Mode::reference && cap<=4096) NEED(s.spilled>0);
    cache.clear();
    NEED(!cache.snapshot().allocated);
    for(auto [k,v]:model) NEED(!cache.find(k));
    std::printf("mode %u cap %zu compared %llu spilled %llu size %zu\n",
        unsigned(mode),cap,s.compared,s.spilled,s.allocated);
}

void concurrent(Mode mode,std::size_t cap) {
    auto old = std::make_unique<Legacy>();
    auto table = std::make_unique<Table>(*old,mode,cap);
    auto& c=*table;
    constexpr unsigned n=8;
    std::barrier sync{n};
    std::vector<std::thread> workers;
    for(unsigned j=0;j<n;++j) workers.emplace_back([&,j]() {
        sync.arrive_and_wait();
        for(unsigned i=0;i<24000;++i){
            auto id=Key(0xfe000000u|(j<<12)|(i&4095));
            auto* a=&objects[j];
            auto* b=&objects[j+20];
            c.publish(id,a,noop);
            c.prime(id,b);
            NEED(c.find(id)==a);
            c.publish(id,b,[](bool replaced){NEED(replaced);});
            NEED(c.find(id)==b);
            c.erase(id);
            NEED(!c.find(id));
        }
        sync.arrive_and_wait();
        for(unsigned i=0;i<20480;++i) {
            auto id=Key(i&255);
            if (!j && i%257==0) c.clear();
            if ((j+i)%7==0) c.erase(id);
            else c.publish(id,&objects[j],noop);
            auto q=c.find(id);
            NEED(!q || (q>=&objects[0] && q<&objects[n]));
        }
    });
    for(auto& th:workers) th.join();
    auto s=c.snapshot();
    NEED(!s.different && s.resets==80 && s.allocated<=cap);
    if (mode==Mode::audit) NEED(s.compared+s.spilled==s.reads+s.primes+s.erases+s.updates);
    c.clear();
    for(unsigned i=0;i<256;++i) NEED(!c.find(i));
    std::printf("concurrent mode %u cap %zu total %llu mismatches %llu\n",
        unsigned(mode),cap,s.reads+s.primes+s.updates+s.erases,s.different);
}

void divergence() {
    auto old=std::make_unique<Legacy>();
    auto store=std::make_unique<Table>(*old,Mode::audit);
    old->prime(5,&objects[1]);
    NEED(store->find(5)==&objects[1]);
    NEED(store->snapshot().different==1);
    store->clear();
    NEED(!store->find(5));
    auto live=std::make_unique<Table>(*old,Mode::accelerated,4096);
    live->prime(0,&objects[1]);
    live->prime(256,&objects[2]);
    NEED(live->find(0)==&objects[1] && live->find(256)==&objects[2]);
    NEED(live->snapshot().spilled==2);
    live->clear();
    NEED(!live->find(0) && !live->find(256));
}

std::uint64_t measure(Mode mode) {
    constexpr unsigned count=1024*1024;
    auto old=std::make_unique<Legacy>();
    auto table=std::make_unique<Table>(*old,mode);
    Key r=15377;
    std::uint64_t total=0;
    auto id=[](Key x) { return x%2 ? (x/4096u)<<24 | (x&4095) : 0xfe000000u | ((x>>8)<<12) | (x&255); };
    auto begin=Clock::now();
    for(unsigned i=0;i<count;++i)
        table->publish(id(i),&objects[i&4095],noop);
    auto middle=Clock::now();
    for(unsigned i=0;i<4*count;++i) {
        Key x=next(r)&(count-1);
        auto ptr=table->find(id(x));
        NEED(ptr);
        total+=*ptr;
    }
    auto end=Clock::now();
    auto s=table->snapshot();
    std::printf("synthetic mode %u write %.3f read %.3f MiB %.3f checksum %llu\n",
        unsigned(mode),std::chrono::duration<double>(middle-begin).count(),
        std::chrono::duration<double>(end-middle).count(),s.allocated/1048576.,total);
    return total;
}

int main() {
    for(unsigned i=0;i<objects.size();++i) objects[i]=i+1;
    sequence(Mode::reference,0);
    for(auto mode:{Mode::audit,Mode::accelerated}) {
        for(std::size_t cap:{0u,2048u,4096u,32u*1024u*1024u}) sequence(mode,cap);
        concurrent(mode,4096);
        concurrent(mode,Table::defaultCap);
    }
    divergence();
    auto reference=measure(Mode::reference);
    for (auto mode : {Mode::accelerated,Mode::accelerated,Mode::reference,Mode::reference,Mode::accelerated})
        NEED(measure(mode)==reference);
}
