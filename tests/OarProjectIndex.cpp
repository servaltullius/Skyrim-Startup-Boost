#include "../startup/oar/ProjectIndex.h"
#include <algorithm>
#include <array>
#include <cstdio>
#include <random>
#include <stdexcept>

using namespace startup::suite::OarProjects;
static void check(bool ok) {
    if(!ok) throw std::runtime_error("OAR index mismatch");
}

// Compare against fresh native sorts at each step, including changed
// priorities and different initial orders for otherwise identical rows.
static void compareOrders() {
    std::mt19937 engine(0x41524f);
    std::size_t skipped{},compared{};
    for(int size:{1,2,3,16,31,32,33,64,127,512}) {
        std::vector<int> owners(size);
        for(int distinct:{1,2,7,1000}) {
            std::vector<Entry> native;
            for(auto& owner:owners)
                native.push_back({&owner,int(engine()%distinct)-3,engine()%4==0,engine()%8==0});
            std::shuffle(native.begin(),native.end(),engine);
            auto fast=native;
            Order observed;
            auto get=[&](std::size_t i){return fast.at(i);};
            auto update=[](auto& entries) {
                unsigned flags{};
                for(const auto& row:entries) flags|=unsigned(row.interrupt)+2u*row.echo;
                std::ranges::sort(entries,[](const Entry& a,const Entry& b){return a.priority>b.priority;});
                return flags;
            };
            unsigned state{};
            for(int i=0;i<250;++i) {
                if(i%29==7) {
                    auto k=engine()%size;
                    native[k].interrupt=!native[k].interrupt;
                    native[k].priority+=5;
                    fast[k]=native[k];
                }
                if(i%41==9) {
                    std::reverse(native.begin(),native.end());
                    std::reverse(fast.begin(),fast.end());
                }
                const auto expected=update(native);
                const bool repeat=observed.same(fast.size(),state,get);
                if(repeat && observed.ready()) ++skipped;
                else {
                    state=update(fast);
                    observed.remember(fast.size(),state,get,repeat);
                }
                check(fast==native && state==expected);
                ++compared;
            }
        }
    }
    check(skipped>0 && skipped<compared);
    std::printf("PASS %zu order and flag comparisons, %zu stable skips\n",compared,skipped);
}
int main() {
    compareOrders();
    Names names;
    std::vector<std::string> data{"A.hkx","b.hkx","A.hkx","folder/C.hkx","가.hkx"};
    auto read=[&](std::size_t i){ return data.at(i).c_str(); };
    check(names.extend(data.size(),read));
    check(names.find("A.hkx")==0 && names.find("가.hkx")==4 && !names.find("a.hkx"));
    check(!names.find("folder\\C.hkx"));
    for(int i=0;i<10000;++i) data.push_back(std::to_string(i));
    check(names.extend(data.size(),read) && names.find("9999")==10004 && names.find("A.hkx")==0);
    check(!names.extend(200,read) && !names.extend(65536,read));
    check(!names.extend(data.size()+1,[](std::size_t)->const char*{return nullptr;}));
    int a{},b{},c{};
    std::array<Entry,3> list{{{&a,9,false,false},{&b,9,false,false},{&c,3,false,true}}};
    auto get=[&](std::size_t i){return list.at(i);};
    Order history;
    for(unsigned i=0;i<8;++i) {
        const bool repeat=history.same(list.size(),2,get);
        std::swap(list[0],list[1]);
        history.remember(list.size(),2,get,repeat);
        check(!history.ready());
    }
    for(int i=0;i<2;++i) history.remember(list.size(),2,get,history.same(list.size(),2,get));
    check(history.ready() && history.same(3,2,get));
    check(!history.same(3,1,get) && !history.same(2,2,get));
    list[2].priority=2;
    check(!history.same(3,2,get));
    list[2].priority=3;
    list[0].interrupt=true;
    check(!history.same(3,2,get));
    list[0].interrupt=false;
    list[2].echo=false;
    check(!history.same(3,2,get));
    list[2].echo=true;
    std::swap(list[0],list[1]);
    check(!history.same(3,2,get));
    std::puts("PASS first-match names, append, shrink, bounds, ties, cycles, priorities and flags");
}
