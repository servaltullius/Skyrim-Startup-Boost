#pragma once
#include "Choice.h"
#include <Windows.h>
#include <vector>

namespace startup::schedule {
struct Snapshot {
    ULONG64 cycles[64]{};
    ULONG bytes{sizeof(cycles)};
    bool ok{};
    void take() noexcept {
        ok=GetActiveProcessorGroupCount()==1 && QueryIdleProcessorCycleTimeEx(0,&bytes,cycles) &&
           bytes==GetActiveProcessorCount(0)*sizeof(ULONG64) && bytes<=sizeof(cycles);
    }
};
using CpuIds=std::array<ULONG,64>;
inline bool rankScores(const Snapshot& before,Slots& scores,CpuIds* mapping=nullptr){
    scores={};
    if(!before.ok)return false;
    Snapshot now;
    now.take();
    if(!now.ok || now.bytes!=before.bytes)return false;
    DWORD count{};
    if(!GetProcessDefaultCpuSets(GetCurrentProcess(),nullptr,0,&count) || count)return false;
    DWORD_PTR process{},system{};
    if(!GetProcessAffinityMask(GetCurrentProcess(),&process,&system) || process!=system)return false;
    ULONG bytes=0;
    GetSystemCpuSetInformation(nullptr,0,&bytes,GetCurrentProcess(),0);
    if(!bytes || bytes>(1U<<20))return false;
    std::vector<std::uint64_t> buffer((bytes+7)/8);
    auto raw=reinterpret_cast<unsigned char*>(buffer.data());
    if(!GetSystemCpuSetInformation(reinterpret_cast<PSYSTEM_CPU_SET_INFORMATION>(raw),bytes,
                                   &bytes,GetCurrentProcess(),0))return false;
    unsigned seen{};
    for(ULONG offset=0;offset<bytes;){
        if(bytes-offset<sizeof(SYSTEM_CPU_SET_INFORMATION))return false;
        const auto& info=*reinterpret_cast<const SYSTEM_CPU_SET_INFORMATION*>(raw+offset);
        if(info.Size<sizeof(info) || info.Size>bytes-offset || info.Size%alignof(std::uint64_t))return false;
        offset+=info.Size;
        if(info.Type!=CpuSetInformation)continue;
        auto& c=info.CpuSet;
        const unsigned i=c.LogicalProcessorIndex;
        if(c.Group || i>=64 || i>=now.bytes/sizeof(ULONG64) || scores[i].known ||
           now.cycles[i]<before.cycles[i])return false;
        if(mapping)(*mapping)[i]=c.Id;
        scores[i]={true,!c.Parked && !c.Allocated && !c.RealTime,c.CoreIndex,
                   c.EfficiencyClass,now.cycles[i]-before.cycles[i]};
        ++seen;
    }
    return seen>=2 && seen*sizeof(ULONG64)==now.bytes;
}

inline unsigned preferred(HANDLE h) noexcept {
    PROCESSOR_NUMBER id{};
    return GetThreadIdealProcessorEx(h,&id) && id.Group==0?id.Number:none;
}
} // namespace startup::schedule
