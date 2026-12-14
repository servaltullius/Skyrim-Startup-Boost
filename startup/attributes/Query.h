// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Projection.h"
namespace startup::projection {
struct Stats {
    std::atomic<std::uint64_t> calls{},filtered{},records{},proof{},eligible{},observed{},failed{},
         differences{},timeDiff{},sizeDiff{},flagsDiff{},served{};
};
struct State {
    std::array<Proof<1<<17>,2> proofs{};
    std::array<Stats,6> stats{};
    std::atomic<bool> suspect{};
};
inline State& state() {
    static auto* owner=new State;
    return *owner;
}
inline std::atomic<unsigned> marker{},phase{};
inline std::atomic<DWORD> owner{};
bool pick(std::wstring_view name,Metadata& data,const std::byte*& token) noexcept;

template<class Info,class Read>
inline NTSTATUS query(POBJECT_ATTRIBUTES oa,Info* output,Read&& read) {
    const auto stage=phase.load(std::memory_order_acquire);
    if(!stage || stage>3)return read();
    auto& context=state();
    constexpr unsigned type=std::is_same_v<Info,FILE_BASIC_INFORMATION>?0:1;
    auto& s=context.stats[(stage-1)*2+type];
    ++s.calls;
    const auto mode=marker.load();
    if(!mode || context.suspect.load() || !output || !oa || oa->RootDirectory!=nullptr ||
       oa->Attributes!=OBJ_CASE_INSENSITIVE || oa->SecurityDescriptor || oa->SecurityQualityOfService ||
       !oa->ObjectName || !oa->ObjectName->Buffer || (oa->ObjectName->Length&1) ||
       oa->ObjectName->Length>oa->ObjectName->MaximumLength)return read();
    ++s.filtered;
    const auto name=path(std::wstring_view(oa->ObjectName->Buffer,oa->ObjectName->Length/sizeof(wchar_t)));
    Metadata candidate{};
    const std::byte* token{};
    if(name.empty() || !pick(name,candidate,token) || !token)return read();
    ++s.records;
    auto& memo=context.proofs[type];
    const bool known=memo.confirmed(token);
    if(known){
        ++s.proof;
        auto n=++s.eligible;
        if(mode==2 && (n-1)%64!=0){
            candidate.project(*output);
            ++s.served;
            return STATUS_SUCCESS;
        }
    }
    const auto status=read();
    if(status!=STATUS_SUCCESS){
        ++s.failed;
        memo.forget(token);
        if(known)context.suspect=true;
        return status;
    }
    ++s.observed;
    if(candidate.same(*output))memo.note(token);
    else{
        memo.forget(token);
        ++s.differences;
        if(output->CreationTime.QuadPart!=candidate.created || output->LastAccessTime.QuadPart!=candidate.accessed ||
           output->LastWriteTime.QuadPart!=candidate.written || output->ChangeTime.QuadPart!=candidate.changed)++s.timeDiff;
        if(output->FileAttributes!=candidate.attributes)++s.flagsDiff;
        if constexpr(type==1){
            if(output->AllocationSize.QuadPart!=candidate.allocated || output->EndOfFile.QuadPart!=candidate.eof)++s.sizeDiff;
        }
        if(known)context.suspect=true;
    }
    return status;
}

inline BOOL update(unsigned stage,unsigned mode) noexcept {
    if(stage>3 || mode>2)return FALSE;
    try{
        if(stage==1){
            if(owner.exchange(GetCurrentThreadId()))return FALSE;
            (void)state();
            marker=mode;
        }
        if(!owner || marker.load()!=mode)return FALSE;
        phase=stage;
        if(stage)return TRUE;
        auto log=spdlog::get("usvfs");
        if(!log)return FALSE;
        const auto pid=GetCurrentProcessId();
        auto& ctx=state();
        for(unsigned i=0;i<ctx.stats.size();++i){
            auto& s=ctx.stats[i];
            log->info("STARTUPSTAT2 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
               pid,mode,i/2+1,i%2,s.calls.load(),s.filtered.load(),s.records.load(),s.proof.load(),
               s.eligible.load(),s.observed.load(),s.failed.load(),s.differences.load(),s.timeDiff.load(),
               s.sizeDiff.load(),s.flagsDiff.load(),s.served.load());
        }
        log->info("STARTUPSTATEND2 {} {} {}",pid,mode,int(ctx.suspect.load()));
        return TRUE;
    }catch(...){return FALSE;}
}
} // namespace startup::projection
extern "C" BOOL WINAPI usvfsStartupPathsV1(unsigned stage,unsigned mode) noexcept {
    return startup::projection::update(stage,mode);
}
