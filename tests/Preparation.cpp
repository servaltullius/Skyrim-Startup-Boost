#include "../startup/combo/Preparation.h"
#include <array>
#include <atomic>
#include <cstdio>
#include <future>
#include <stdexcept>
using namespace startup::ready;

namespace {
struct Slot {
    explicit Slot(const char*) {}
    int serial{};
    bool ready{};
};
using Trial=Preparation<Slot>;
void require(bool value) {if(!value)throw std::logic_error("preparation test");}
int matrix() {
    int checks=0;
    for(unsigned bits=0;bits<1024;++bits){
        Trial state("test");
        int requests=0;
        Slot* first=nullptr;
        bool pending=true;
        auto get=[&](Slot& slot) {
            require(!slot.serial);
            slot.serial=++requests;
            if(pending && (bits&1))throw std::runtime_error("simulated failure");
            if(pending){first=&slot;slot.ready=(bits&2)!=0;return bool(bits&4);}
            require(&slot!=first);
            slot.ready=(bits&8)!=0;
            return bool(bits&16);
        };
        auto check=[&](Slot& slot){return slot.ready;};
        const bool local1=bits&32,local2=bits&64,drift=bits&128,change=bits&256,prepare=bits&512;
        if(prepare){
            try{state.prepare(1,local1,get,check);}catch(const std::runtime_error&){}
            state.prepare(1,local1,get,check);
        }
        require(requests==int(prepare&&!local1));
        bool early_ok=prepare && !local1 && !drift && !change && (bits&7)==6;
        pending=false;
        if(first && change)first->ready=false;
        const auto late=state.select(drift?2:1,local2,get,check);
        const auto expected=local2?Using::local:early_ok?Using::early:
            (bits&24)==24?Using::regular:Using::native;
        require(late.source==expected);
        require((late.resource!=nullptr)==(expected!=Using::native));
        if(expected==Using::early)require(late.resource==first && late.resource->ready);
        if(expected==Using::regular)require(late.resource!=first && late.resource->ready);
        require(requests==int(prepare&&!local1)+int(!local2&&!early_ok));
        require(!state.select(1,false,get,check).resource);
        int count=requests;
        state.prepare(1,false,get,check);
        require(count==requests);
        ++checks;
    }
    return checks;
}
}
int main(){
    std::future<int> work[6];
    for(auto& job:work)job=std::async(std::launch::async,matrix);
    int num=0;
    for(auto& job:work)num+=job.get();
    for (int attempt=0;attempt<48;++attempt) {
        Trial t("mock");
        std::atomic<int> selected{},allocations{};
        auto get=[&](Slot& s){++allocations;return s.ready=true;};
        auto check=[](Slot& s){return s.ready;};
        std::array<std::future<void>,8> jobs;
        for(int j=0;j<8;++j)jobs[j]=std::async(std::launch::async,[&,j]{
            if(j%2==0)t.prepare(1,false,get,check);
            else if(t.select(1,false,get,check).resource)++selected;
        });
        for(auto& job:jobs)job.get();
        require(selected==1 && allocations==1);
    }
    std::printf("%d readiness cases, 48 one-consumer checks passed\n",num);
}
