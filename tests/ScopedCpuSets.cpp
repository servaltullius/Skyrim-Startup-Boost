#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include "../startup/schedule/ScopedCpuSets.h"
#include <iostream>
#include <stdexcept>

using namespace startup::schedule;
static void check(bool value){
    if(!value)throw std::runtime_error("test failure");
}
int main(){
    Slots slots{};
    for(unsigned i=0;i<12;++i)slots[i]={true,true,i%6,0,1};
    auto plan=complement(slots,0xfff,3);
    check(plan.primary==0x208 && plan.others==0xdf7 && plan.room==10);
    check(!complement(slots,0xfff,64) && !complement(slots,0xfff,12));
    check(!complement(slots,0x7ff,4));
    slots[0].performance=1;
    check(!complement(slots,0xfff,4));
    slots[0].performance=0;
    slots[0].available=false;
    check(!complement(slots,0xfff,4));
    slots[0].available=true;
    slots[0].core=1;
    check(!complement(slots,0xfff,4));
    SetList sets;
    CpuIds ids{};
    check(!sets.assign(ids,0xfff));
    for(unsigned i=0;i<12;++i)ids[i]=99-i;
    check(sets.assign(ids,0xfff) && sets.count==12 && sets.items[0]==88);
    // Exercise real Windows APIs only for this short-lived test process.
    auto initial=SetList{};
    check(initial.current());
    if(initial.count>0){std::cout<<"preserved prior CPU sets\n";return 0;}
    Snapshot before;before.take();Sleep(85);
    if(!rankScores(before,slots,&ids)){std::cout<<"topology skipped\n";return 0;}
    DWORD_PTR process{},system{};
    check(GetProcessAffinityMask(GetCurrentProcess(),&process,&system) && process==system);
    HANDLE self=GetCurrentThread();
    const unsigned cpu=startup::schedule::select(slots,preferred(self));
    if(!complement(slots,process,cpu)){std::cout<<"unsupported layout\n";return 0;}
    startup::placement::Placement placement;
    placement.select(self,cpu,true);
    check(!placement.error);
    for (unsigned i=0;i<3;++i){
        Scope scope;
        scope.enter(slots,ids,self,cpu,i!=0,i==2?60u:10000u);
        SetList during;
        check(during.current());
        check(during.count==(i?static_cast<unsigned>(std::popcount(process)-2):0u));
        check(GetCurrentProcessorNumber()==cpu && startup::placement::mask(self)==(1ull<<cpu));
        if(i==2){
            for(int n=0;n<100&&during.count;++n){Sleep(10);check(during.current());}
            check(!during.count);
        }
        auto r=scope.finish();
        check(!r.error && !r.remaining && r.restored && r.timeout==unsigned(i==2));
        check(scope.finish().restored);
        SetList after;
        check(after.current()&&initial.equals(after));
    }
    {
        Scope other;
        other.enter(slots,ids,self,cpu,true);
        check(initial.apply());
        auto v=other.finish();
        check(v.error==8 && !v.restored && v.remaining==0);
    }
    placement.release(self);
    check(!placement.error && placement.restored==placement.initial);
    std::cout<<"paired layout, watchdog, preservation and restore OK\n";
}
