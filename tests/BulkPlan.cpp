// SPDX-License-Identifier: GPL-3.0-or-later
#include "../startup/bulk/Plan.h"
#include <string>
#include <random>
#include <vector>
#include <iostream>
#include <set>
#include <cassert>

namespace {
using startup::bulk::Plan;
struct Entry {
    size_t source;
    std::wstring virtualName;
};
void boundaries(){
    Plan p;
    std::vector<Entry> e{{2,L"a"},{1,L"가"},{2,L"x"},{3,L"x"}};
    const auto ready=[](size_t n){return n!=1;};
    p.select(e,0,20,128,12,8,32,ready);
    assert(p.count==1 && p.covered==2 && p.sources[0]==2);
    p.select(e,0,20,130,12,8,32,ready);
    assert(p.count==1 && p.covered==3);
    p.select(e,0,20,176,12,8,32,ready);
    assert(p.count==2 && p.covered==4 && p.sources[1]==3);
    e[2].source=static_cast<size_t>(-1);
    p.select(e,0,20,4096,0,8,64,ready);
    assert(p.covered==2 && p.count==1);
    e[1].virtualName.clear();
    p.select(e,1,20,4096,0,8,64,ready);
    assert(!p.covered && !p.count);
    p.select(e,0,20,4096,0,3,64,ready);
    assert(!p.covered && !p.count);
    p.select(e,0,20,10,static_cast<size_t>(-1),8,64,ready);
    assert(!p.covered && !p.count);
}
}
int main(){
    boundaries();
    std::mt19937 gen(2974);
    for (int trial=0;trial<5000;++trial){
        std::vector<Entry> entries;
        std::size_t sources=6+gen()%350, count=gen()%350;
        for (std::size_t i=0;i<count;++i)
            entries.push_back({gen()%sources,std::wstring(1+gen()%95,L'Z')});
        auto bytes=static_cast<size_t>(gen()%65000);
        auto used=static_cast<size_t>(gen()%300);
        auto start=gen()%(entries.size()+1);
        size_t align=size_t(1)<<(gen()%4), header=1+gen()%130;
        Plan p;
        auto need=[](size_t i){return i%5!=2;};
        p.select(entries,start,sources,bytes,used,align,header,need);
        std::set<size_t> seen;
        std::vector<size_t> want;
        size_t j=0;
        for (;start+j<count && j<startup::bulk::maximum;++j) {
            size_t pos=(used+align-1)/align*align;
            Entry& e=entries[start+j];
            size_t end=pos+header+e.virtualName.size()*2;
            if(end>bytes)break;
            used=end;
            if (need(e.source) && seen.insert(e.source).second) want.push_back(e.source);
        }
        assert(j==p.covered && p.count==want.size());
        assert(std::equal(want.begin(),want.end(),p.sources.begin()));
    }
    std::cout<<"Plan boundaries and 5000 randomized lists passed\n";
}
