#include "../startup/strprobe/Measure.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <thread>
using namespace startup::strprobe;
static_assert(bypass(false,false)==csHighMixed && bypass(false,true)==csHighSame);
static_assert(bypass(true,false)==csOther && bypass(true,true)==csAsciiSame);
int main(){
    std::array<std::thread,8> workers;
    for(auto& thread:workers)thread=std::thread([](){
        for(unsigned i=0;i<65536;i++){
            Scope t(ciOther);
            if(i&1u)++inserts;
            if(i%4==0)t.kind=csHighSame;
        }
    });
    for(auto& thread:workers)thread.join();
    auto& other=metrics[ciOther];
    auto& same=metrics[csHighSame];
    assert(other.calls==393216 && other.inserted==262144);
    assert(same.calls==131072 && !same.inserted.load());
    for(auto k:{ciOther,csHighSame}){
        auto& row=metrics[k];
        assert(row.samples>row.calls/90 && row.samples<row.calls/45);
        assert(row.ticks>0 && row.ticks>=row.longest);
    }
    for(unsigned i=0;i<count;++i)if(i!=ciOther && i!=csHighSame)assert(metrics[i].calls==0);
    std::printf("8 threads / 524288 routes / %llu sampled\n",other.samples.load()+same.samples.load());
}
