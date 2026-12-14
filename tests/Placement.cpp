#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "../startup/schedule/Placement.h"
#include <thread>
#include <cassert>
#include <iostream>
using namespace startup::placement;

int main(){
    static_assert(proposal(0x7,0x7,0x7,2)==0);
    static_assert(proposal(0xff,0xffff,0xff,2)==0);
    static_assert(proposal(0xff,0xff,0x33,1)==0);
    static_assert(proposal(0xff,0xff,0xff,9)==0);
    static_assert(proposal(0xff,0xff,0xff,8)==0);
    static_assert(proposal(0xff,0xff,0xff,7)==128);
    static_assert(proposal(~Bits{},~Bits{},~Bits{},64)==0);
    static_assert(proposal(~Bits{},~Bits{},~Bits{},63)==(Bits{1}<<63));
    const auto original=mask(GetCurrentThread());
    unsigned completed{};
    std::jthread own([&] {
        auto thread=GetCurrentThread();
        const auto start=mask(thread);
        if(!defaults(thread) || std::popcount(start)<4)return;
        auto bit=static_cast<unsigned>(std::countr_zero(start));
        for (bool change:{false,true}){
            Placement p;
            p.select(thread,bit,change);
            assert(!p.error && p.initial==start && p.target==(Bits{1}<<bit));
            assert(p.applied==(change?p.target:start));
            if(change)assert(GetCurrentProcessorNumber()==bit);
            p.release(thread);
            assert(!p.error && p.restored==start && mask(thread)==start);
            p.release(thread);
            assert(!p.error);
            ++completed;
        }
        Placement fail;
        fail.select(thread,64,true);
        assert(fail.error && !fail.applied && start==mask(thread));
    });
    own.join();
    assert(mask(GetCurrentThread())==original);
    std::cout<<"Completed "<<completed<<" placement tests on the test thread. Original mask "<<original<<"\n";
    return completed==2?0:1;
}
