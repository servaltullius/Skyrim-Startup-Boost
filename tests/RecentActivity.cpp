#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "../startup/schedule/Placement.h"
#include "../startup/schedule/RecentActivity.h"
#include <cassert>
#include <thread>
#include <chrono>
#include <iostream>

int main(){
    using namespace startup::schedule;
    using namespace startup::placement;
    Snapshot bad;
    Slots scores{};
    assert(!rankScores(bad,scores));
    Snapshot before;
    before.take();
    std::this_thread::sleep_for(std::chrono::milliseconds(20));
    const auto root=mask(GetCurrentThread());
    bool exercised=false;
    if(!rankScores(before,scores)){
        std::cout<<"Unsupported layout. No thread was changed.\n";
        return 2;
    }
    std::jthread worker([&]{
        auto h=GetCurrentThread();
        const auto priority=GetThreadPriority(h);
        unsigned i=startup::schedule::select(scores,preferred(h));
        if(i==none || !defaults(h) || std::popcount(mask(h))<4)return;
        assert(scores[i].known && scores[i].available && scores[i].idle);
        for(bool enabled:{false,true}){
            const auto initial=mask(h);
            Placement exp;
            exp.select(h,i,enabled);
            assert(!exp.error);
            assert(exp.applied==(enabled?exp.target:initial));
            if(enabled)assert(GetCurrentProcessorNumber()==i);
            exp.release(h);
            assert(!exp.error && exp.restored==initial && mask(h)==initial &&
                   GetThreadPriority(h)==priority);
            exercised=true;
        }
    });
    worker.join();
    assert(mask(GetCurrentThread())==root);
    if(!exercised)return 3;
    std::cout<<"Passed ranking, application, restoration and priority checks\n";
}
