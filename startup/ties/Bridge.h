#pragma once
#include <atomic>
#include <filesystem>
#ifdef STARTUP_STATIONARY_ONLY
#include "Stationary.h"
#else
#include "Order.h"
#endif

namespace startup::ties {
struct Summary {
    std::atomic_size_t tied{}, stable{}, cycled{}, fallback{}, predicted{}, executed{}, entries{}, different{}, audited{};
};
inline Summary cumulative;
inline bool enabled() {
    static const bool fast = [] {
        std::error_code ec;
        return std::filesystem::is_regular_file("Data/SKSE/Plugins/OARStartup.fastSort",ec) && !ec;
    }();
    return fast;
}
template <class V, class Priority>
void update(V& v, std::size_t runs, Priority priority) {
    const bool audit = !enabled() || cumulative.different.load() ||
        ((cumulative.stable.load() + cumulative.cycled.load() + 1) % 128 == 0);
    const auto r = refresh(v, runs, priority, audit);
    if (!r.tied) return;
    ++cumulative.tied;
    cumulative.stable += r.stable;
    cumulative.cycled += r.cycled;
    cumulative.fallback += r.fallback;
    cumulative.predicted += r.predicted;
    cumulative.executed += r.executed;
    cumulative.entries += r.entries;
    cumulative.different += r.different;
    if (audit) cumulative.audited += r.entries;
}
inline void trace() {
    logger::info("OART1 fast={} ties={} fixed={} cycles={} fallback={} predicted={} executed={} positions={} audited={} mismatches={}",
        enabled()?1:0,cumulative.tied.load(),cumulative.stable.load(),cumulative.cycled.load(),
        cumulative.fallback.load(),cumulative.predicted.load(),cumulative.executed.load(),cumulative.entries.load(),
        cumulative.audited.load(),cumulative.different.load());
}
} // namespace startup::ties
