#pragma once
#include <array>
#include <chrono>
#include <atomic>
#include <cstdint>
#include <string>
#include <spdlog/spdlog.h>

// Per-process diagnostic counters. Only the SKSE client thread writes, and only
// from PostPostLoad to InputLoaded. No per-path logging, stack or API arguments.
namespace StartupCost {
using Number=std::uint64_t;
enum Metric : std::size_t {
    open_dir, open_other, inner_open, create_dir, create_other, listing, close_file,
    first_file, regular_open, mapped_open, folder_snapshot, ready_stat, disabled_stat,
    synthesized, read_record, expired, no_layout, bad_stat, dirty_target, total
};
struct Measurement {
    Number n{},ns{},high{};
};
inline std::array<Measurement,total> bins{};
inline std::atomic<std::uint32_t> owner{};
inline Number start{};
inline Number now() noexcept {
    using namespace std::chrono;
    return duration_cast<nanoseconds>(steady_clock::now().time_since_epoch()).count();
}
inline bool on() noexcept {
    auto t=owner.load(std::memory_order_relaxed);
    return t && t==GetCurrentThreadId();
}
inline void add(Metric m) noexcept { if(on()) ++bins[m].n; }
struct Scope {
    Number entered;
    Metric m;
    explicit Scope(Metric metric) noexcept:entered(on()?now():0),m(metric){}
    ~Scope() {
        if (entered) {
            const auto time=now()-entered;
            auto& b=bins[m]; b.ns+=time; ++b.n;
            if (b.high<time) b.high=time;
        }
    }
};
inline void begin() noexcept {
    start=now();
    owner.store(GetCurrentThreadId());
}
inline void finish() noexcept {
    const auto tid=owner.exchange(0);
    const auto dt=now()-start;
    try {
        if (auto log=spdlog::get("usvfs")) {
            std::string row;
            for (auto& v:bins) row+=" "+std::to_string(v.n)+","+std::to_string(v.ns)+","+std::to_string(v.high);
            log->info("STARTUPCOST1 {} {} {}{}",GetCurrentProcessId(),tid,dt,row);
        }
    } catch (...) {}
}
}
