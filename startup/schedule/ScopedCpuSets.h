#pragma once
#include "CorePlan.h"
#include "Placement.h"
#include "RecentActivity.h"
#include <algorithm>
#include <mutex>

// Optional local CPU-set experiment for a single process. The loader affinity
// already selected in Placement remains authoritative. No hard affinity,
// priority, power plan or scheduling rule of other applications is changed.
namespace startup::schedule {
struct SetList {
    CpuIds items{};
    ULONG count{};
    bool current() noexcept {
        count=0;
        if(!GetProcessDefaultCpuSets(GetCurrentProcess(),items.data(),
                                     static_cast<ULONG>(items.size()),&count) || count>items.size())return false;
        std::sort(items.begin(),items.begin()+count);
        return true;
    }
    bool assign(const CpuIds& ids, std::uint64_t flags) noexcept {
        count=0;
        for(unsigned i=0;i<ids.size();++i)
            if(flags&(1ull<<i))items[count++]=ids[i];
        std::sort(items.begin(),items.begin()+count);
        return count && std::adjacent_find(items.begin(),items.begin()+count)==items.begin()+count;
    }
    bool equals(const SetList& other) const noexcept {
        return count==other.count && count<=items.size() &&
               std::equal(items.begin(),items.begin()+count,other.items.begin());
    }
    bool apply() const noexcept {
        return count<=items.size()&&SetProcessDefaultCpuSets(GetCurrentProcess(),count?items.data():nullptr,count);
    }
};
struct SetReport {
    CorePlan plan;
    unsigned active{},chosen{none},remaining{},applied{},restored{},timeout{},error{};
    std::uint64_t siblingIdle{},peerIdle{};
};

class Scope {
    std::mutex gate;
    SetList original,proposed;
    PTP_TIMER guard{};
    bool ours{};
    Snapshot begin;
    SetReport values{};
    bool done{};
    void undo(bool expired) noexcept {
        std::scoped_lock hold(gate);
        if(ours){
            if(expired)values.timeout=1;
            SetList current;
            if(!current.current() || !current.equals(proposed)){
                values.error=8; // leave external changes alone
            }else if(!original.apply() || !current.current() || !current.equals(original)){
                values.error=9;
            }else{
                values.restored=1;
            }
            ours=false;
        }
    }
    static void CALLBACK recover(PTP_CALLBACK_INSTANCE,void* context,PTP_TIMER) noexcept {
        static_cast<Scope*>(context)->undo(true);
    }
public:
    Scope()=default;
    Scope(const Scope&)=delete;
    // Owner thread calls enter/finish only once. A timer is a backstop for
    // interrupted launches and suspended progress, not the normal release.
    void enter(const Slots& slots,const CpuIds& ids,HANDLE foreground,unsigned chosen,
               bool enable,DWORD deadline=120000) noexcept {
        const auto prior=GetLastError();
        {
            std::scoped_lock hold(gate);
            setup(slots,ids,foreground,chosen,enable,deadline);
        }
        SetLastError(prior);
    }
    SetReport finish() noexcept {
        auto last=GetLastError();
        if(!done){
            done=true;
            Snapshot end;
            end.take();
            if(guard){
                SetThreadpoolTimer(guard,nullptr,0,0);
                WaitForThreadpoolTimerCallbacks(guard,TRUE);
                CloseThreadpoolTimer(guard);
                guard=nullptr;
            }
            undo(false);
            SetList now;
            if(now.current()){
                values.remaining=now.count;
                if(!values.active && now.equals(original))values.restored=1;
            }else values.error=10;
            if(begin.ok && end.ok && end.bytes==begin.bytes && values.plan){
                for(unsigned i=0;i<64;++i){
                    if(end.cycles[i]<begin.cycles[i]){values.error=11;break;}
                    const auto idle=end.cycles[i]-begin.cycles[i];
                    if(values.plan.others&(1ull<<i))values.peerIdle+=idle;
                    if((values.plan.primary&(1ull<<i)) && i!=values.chosen)values.siblingIdle=idle;
                }
            }
        }
        SetLastError(last);
        return values;
    }
private:
    void setup(const Slots& slots,const CpuIds& ids,HANDLE foreground,unsigned chosen,
               bool enable,DWORD deadline) noexcept {
        auto& v=values;
        if(done || guard || v.chosen!=none){v.error=12;return;}
        v.chosen=chosen;
        v.active=enable;
        DWORD_PTR process{},system{};
        if(!foreground || GetProcessIdOfThread(foreground)!=GetCurrentProcessId() ||
           !placement::defaults(foreground) || !GetProcessAffinityMask(GetCurrentProcess(),&process,&system) ||
           process!=system || chosen>=64 || placement::mask(foreground)!=(1ull<<chosen) ||
           !original.current()||original.count){v.error=1;return;}
        v.plan=complement(slots,process,chosen);
        SetList all;
        if(!v.plan || !all.assign(ids,process) || !proposed.assign(ids,v.plan.others) ||
           proposed.count!=v.plan.room){v.error=2;return;}
        begin.take();
        if(!begin.ok){v.error=3;return;}
        if(!enable)return;
        guard=CreateThreadpoolTimer(recover,this,nullptr);
        if(!guard){v.error=4;return;}
        LARGE_INTEGER time{};
        time.QuadPart=-10000LL*std::max<DWORD>(1,deadline);
        FILETIME at{time.LowPart,static_cast<DWORD>(time.HighPart)};
        SetThreadpoolTimer(guard,&at,0,0);
        SetList current;
        if(!current.current() || !current.equals(original)){v.error=5;return;}
        if(!proposed.apply()){v.error=6;return;}
        ours=true;
        if(!current.current() || !current.equals(proposed)){
            v.error=7;
            return;
        }
        v.applied=current.count;
    }
};
}
