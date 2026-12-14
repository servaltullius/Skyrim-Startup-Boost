// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include "Plan.h"
#include <atomic>
#include <chrono>
#include <cstdint>
#include <memory>
#include <vector>
#include <spdlog/spdlog.h>

namespace startup::bulk {
using U=std::uint64_t;
inline std::atomic<unsigned> phase{},mode{};
inline std::atomic_flag inBatch{};
struct Event {
    DWORD thread{};
    unsigned phase{},mode{};
    U ns{},start{},scans{},sources{},background{},matched{},compared{},mismatch{},rejected{},entries{},unavailable{};
};
inline std::array<Event,8192> bins{};
inline std::atomic<std::size_t> cursor{};
inline U origin{};
inline U stamp() noexcept {
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}
struct Claim {
    bool locked{!inBatch.test_and_set(std::memory_order_acquire)};
    ~Claim(){ if(locked) inBatch.clear(std::memory_order_release); }
    Claim()=default;
    Claim(const Claim&)=delete;
};
inline bool enabled() noexcept {
    return phase.load(std::memory_order_acquire)!=0;
}
inline BOOL update(unsigned stage,unsigned requested) noexcept {
    if(stage>3 || requested>2) return FALSE;
    if(stage==1){
        if(enabled() || origin) return FALSE;
        origin=stamp();
        mode.store(requested,std::memory_order_release);
    }
    if (!origin) return FALSE;
    if (stage) {
        phase.store(stage,std::memory_order_release);
        return TRUE;
    }
    phase.store(0,std::memory_order_release);
    // Never block a game thread waiting for a logger or a worker.
    Claim active;
    if(!active.locked) return FALSE;
    try {
        auto log=spdlog::get("usvfs");
        if(!log) return FALSE;
        auto n=cursor.load();
        const auto pid=GetCurrentProcessId();
        for(std::size_t i=0;i<n && i<bins.size();++i){
            const auto& b=bins[i];
            log->info("STARTUPBULK1 {} {} {} {} {} {} {} {} {} {} {} {} {} {} {} {}",
                pid,b.thread,b.phase,b.mode,b.start,b.ns,b.scans,b.sources,b.background,
                b.matched,b.compared,b.mismatch,b.rejected,b.entries,b.unavailable,i);
        }
        log->info("STARTUPBULKEND1 {} {} {}",pid,mode.load(),n);
        return n<=bins.size();
    } catch (...) { return FALSE; }
}
} // namespace startup::bulk

extern "C" BOOL WINAPI usvfsStartupBulkV1(unsigned stage,unsigned mode) noexcept {
    return startup::bulk::update(stage,mode);
}
