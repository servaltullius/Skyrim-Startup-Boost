#pragma once
#include "LocalTarget.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <string>

// Per-process startup statistics. No path names are recorded. No condition
// crosses a launch, and control and audit runs always take the original path.
namespace startup::paths {
enum Api : unsigned { openExisting, createExisting, basicInfo, fullInfo, apis };
enum Count : unsigned {
    total, ineligible, afterDelete, unmapped, sourceReject, directory,
    ascii, physical, negative, otherTarget, eligible, checked, difference,
    used, count
};
using Value=std::uint64_t;
struct alignas(64) Bin {std::array<std::atomic<Value>,count> fields{};};
inline std::array<std::array<std::array<Bin,apis>,64>,3> bins{};
inline std::atomic<unsigned> state{};
inline std::atomic_bool ended{}, fault{};
struct Observe {
    unsigned phase=state.load(std::memory_order_acquire);
    unsigned mode=phase&3u;
    Bin* b=nullptr;
    explicit Observe(Api api) noexcept {
        if(phase) {
            b=&bins[(phase>>2u)-1][(GetCurrentThreadId()>>2u)&63u][api];
            add(total);
        }
    }
    void add(Count i) noexcept { if(b)b->fields[i].fetch_add(1,std::memory_order_relaxed); }
};
inline bool redirected(Observe& o, const wchar_t* source,std::size_t original,
                       bool slash, std::string_view value,bool folder,
                       wchar_t* output, std::size_t capacity,std::size_t& length) noexcept {
    if(!o.b || !o.mode || fault.load(std::memory_order_relaxed))return false;
    if(!source || original<8 || slash || !safe(std::wstring_view(source+4,original-4))) {
        o.add(otherTarget);
        return false;
    }
    auto path=value;
    if(folder && !path.empty() && path.back()=='\\')path.remove_suffix(1);
    if(!target(path,output,capacity,length)) {
        o.add(otherTarget);
        return false;
    }
    o.add(eligible);
    if(o.mode==1) {
        try {
            // Same complete, null-terminated linkTarget chosen in the pinned
            // upstream tree. Compare against the slow conversion while locked.
            auto wide=ush::string_cast<std::wstring>(value.data(),ush::CodePage::UTF8);
            if(!wide.empty() && wide.back()==L'\\')wide.pop_back();
            std::replace(wide.begin(),wide.end(),L'/',L'\\');
            const std::wstring expected=LR"(\??\)"+wide;
            o.add(checked);
            if(std::wstring_view(output,length)==expected && output[length]==0)return false;
        } catch(...) {}
        o.add(difference);
        fault.store(true,std::memory_order_relaxed);
        return false;
    }
    o.add(used);
    return true;
}
inline BOOL update(unsigned stage,unsigned requested) noexcept {
    if(stage>3 || requested>2 || ended.load())return FALSE;
    unsigned old=state.load();
    if(stage) {
        if((old>>2u)!=stage-1 || (stage>1 && (old&3u)!=requested))return FALSE;
        return state.compare_exchange_strong(old,(stage<<2u)|requested)?TRUE:FALSE;
    }
    if(!old || (old&3u)!=requested || ended.exchange(true))return FALSE;
    state.store(0,std::memory_order_release);
    try {
        const auto log=spdlog::get("usvfs");
        if(!log)return FALSE;
        for(unsigned s=0;s<3;++s){
            for(unsigned a=0;a<apis;++a) {
                std::string line;
                for(unsigned i=0;i<count;++i) {
                    Value n{};
                    for(auto& stripe:bins[s])n+=stripe[a].fields[i].load();
                    line+=" "+std::to_string(n);
                }
                log->info("STARTUPPATH1 {} {} {} {}{}",GetCurrentProcessId(),requested,s+1,a,line);
            }
        }
        log->info("STARTUPPATHEND1 {} {} {}",GetCurrentProcessId(),requested,int(fault.load()));
        return fault.load()?FALSE:TRUE;
    } catch(...) {return FALSE;}
}
} // namespace startup::paths
extern "C" BOOL WINAPI usvfsStartupPathsV1(unsigned stage,unsigned mode) noexcept {
    return startup::paths::update(stage,mode);
}
