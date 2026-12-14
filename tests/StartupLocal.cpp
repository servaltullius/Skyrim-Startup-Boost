#define NOMINMAX
#include "LocalGate.h"
#include <atomic>
#include <vector>
#include <thread>
#include <cassert>
#include <iostream>
using namespace startup::route;
struct Fallback {
    std::recursive_mutex original;
    std::atomic<unsigned> enters{},exits{};
    void wait(unsigned timeout) {
        assert(timeout==200);
        original.lock();
        ++enters;
    }
    void signal() { ++exits;original.unlock(); }
};

void test(bool mode){
    Gate gate(mode);
    Fallback ref;
    std::atomic<unsigned> active{},overlap{};
    unsigned count{};
    std::vector<std::thread> workers;
    for(unsigned t=0;t<48;++t) workers.emplace_back([&]{
        for(int n=0;n<3000;++n){
            gate.enter(ref);
            if(active.fetch_add(1)!=0)++overlap;
            gate.enter(ref);
            ++count;
            gate.leave(ref);
            if(active.fetch_sub(1)!=1)++overlap;
            gate.leave(ref);
        }
    });
    for(auto& w:workers)w.join();
    assert(!overlap && !active && count==144000);
    assert(ref.enters==ref.exits && ref.enters==(mode?0:288000));
}
int main(){
    assert(!selected(L"G:\\ModOrganizer.exe",L"1"));
    assert(!selected(L"SkyrimSE.exe",L""));
    assert(!selected(L"SkyrimSE.exe",L"11"));
    assert(!selected(L"FakeSkyrimSE.exe",L"1"));
    assert(selected(L"G:/Stock Game/SkyrimSE.exe",L"1"));
    assert(selected(L"g:\\Games\\SkyrImsE.exe",L"1"));
    assert(!requested());
    auto handle=CreateEventW(nullptr,FALSE,TRUE,trialEvent);
    assert(handle && GetLastError()!=ERROR_ALREADY_EXISTS);
    assert(!configured()); // a helper executable does not consume the one-shot event
    assert(requested() && !requested());
    CloseHandle(handle);
    assert(!requested());
    test(false);
    test(true);
    std::cout<<"OK two routes, 288000 pairs, 576000 entries\n";
}
