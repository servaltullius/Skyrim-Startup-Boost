#pragma once
#include <atomic>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>

namespace startup::assets {
namespace fs = std::filesystem;
struct Info {
    std::uint64_t stamp{};
    std::uint64_t size{};
    std::string hash;
};
using Bag = std::unordered_map<std::string,Info>;
struct Worker {
    std::atomic_bool stop{};
    std::mutex mutex;
    std::shared_ptr<const Bag> result;
    std::uint64_t bytes{}, milliseconds{}, fail{}, trees{};
    bool started{};
};
inline Worker& job() {
    static auto* w = new Worker;
    return *w;
}

struct Stats {
    std::atomic<std::shared_ptr<const Bag>> current;
    std::atomic_bool active{};
    std::atomic_size_t entries{};
    std::atomic_size_t requests{}, warm{}, mismatch{}, compared{}, applied{}, original{}, changed{};
};
inline Stats& stats() {
    static auto* counts = new Stats;
    return *counts;
}
inline bool enabled() {
    static const bool fast = [] {
        std::error_code ec;
        return fs::is_regular_file("Data/SKSE/Plugins/OARStartup.fastHash",ec) && !ec;
    }();
    return fast;
}

void start(const std::vector<fs::directory_entry>& roots);
inline void consume() {
    auto& w = job();
    w.stop.store(true);
    std::scoped_lock guard(w.mutex);
    const auto count = w.result ? w.result->size() : std::size_t{};
    logger::info("OARW1 ready={} roots={} count={} bytes={} ms={} failed={}",w.result?1:0,
        w.trees,count,w.bytes,w.milliseconds,w.fail);
    stats().current.store(std::move(w.result));
    stats().active.store(true);
}

// A directory listing and even a successful narrow file open can differ
// from the wide path lookup performed by the virtual file system. Keep every
// original per-path classification. A hash can never admit a new path.
template<class Probe>
inline bool test(const fs::directory_entry&, bool, Probe check) {
    if (stats().active.load()) ++stats().entries;
    return check();
}

struct Hint {
    const Info* info{};
    std::shared_ptr<const Bag> alive;
    bool use{};
    void verify(const std::string& actual) const {
        if (info) {
            ++stats().compared;
            if (info->hash != actual) ++stats().mismatch;
        }
    }
};
inline Hint probe(std::string_view path, std::uint64_t stamp, std::uint64_t size) {
    auto& s=stats();
    Hint hint;
    if (!s.active.load()) return hint;
    ++s.requests;
    hint.alive = s.current.load();
    if (hint.alive && stamp && size) {
        const auto it = hint.alive->find(std::string(path));
        if (it != hint.alive->end()) {
            if (it->second.stamp != stamp || it->second.size != size) {
                ++s.changed;
            } else {
                hint.info=&it->second;
                const auto n=++s.warm;
                hint.use = enabled() && n%64!=1 && !s.mismatch.load();
                if (hint.use) ++s.applied;
            }
        }
    }
    if (!hint.use) ++s.original;
    return hint;
}

inline void finish() {
    auto& s=stats();
    s.active.store(false);
    s.current.store({});
    logger::info("OARH1 fast={} queries={} hinted={} checked={} applied={} native={} changed={} mismatch={}",
        enabled()?1:0,s.requests.load(),s.warm.load(),s.compared.load(),s.applied.load(),s.original.load(),s.changed.load(),s.mismatch.load());
    logger::info("OARV1 total={} checked=0 fast=0 fallback={} mismatch=0",s.entries.load(),s.entries.load());

}
} // namespace startup::assets
