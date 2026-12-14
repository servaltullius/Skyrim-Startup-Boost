// SPDX-License-Identifier: GPL-3.0-or-later
// Internal, read-only native directory lookahead during a single game launch.
#pragma once
#include "Guard.h"
#include <chrono>
#include <thread>
#include <future>
#include <shared_mutex>

class SourceDirectory;
namespace startup::catalog {
inline bool supply(SourceDirectory&,const DirectoryRecordLayout&,std::vector<std::byte>&) noexcept;
using U=std::uint64_t;
inline U now() noexcept {
    using namespace std::chrono;
    return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}
struct Stats {
    std::atomic<U> requests{},found{},accepted{},checked{},different{},entries{},used{},cached{},changed{},liveUs{},copyUs{};
};
struct Warm {
    Guard guard;
    std::array<std::array<Stats,4>,3> bins;
    std::atomic_bool cancelled{},unusable{},done{};
    std::atomic<unsigned> phase{},failed{};
    std::atomic<U> readCount{},readNames{},lists{},records{},gatherUs{},totalUs{},misses{},oversize{};
    std::shared_mutex lock;
    std::filesystem::path data;
    unsigned mode{};
    // Each item is completely filled before it becomes visible to readers.
    using Dir=std::shared_ptr<const SourceDirectory>;
    using Slots=std::unordered_map<std::wstring,Dir>;
    std::array<Slots,2> cache;
    static unsigned slot(FILE_INFORMATION_CLASS cls) noexcept {
        if(cls==FileFullDirectoryInformation)return 0;
        if(cls==FileBothDirectoryInformation)return 1;
        return cls==FileIdBothDirectoryInformation?2:3;
    }
    void start() noexcept;
    bool find(SourceDirectory& local,const DirectoryRecordLayout&,std::vector<std::byte>&);
    bool report();
};
inline std::atomic<std::shared_ptr<Warm>>& running(){
    static auto* state=new std::atomic<std::shared_ptr<Warm>>;
    return *state;
}
inline std::atomic<bool> enabled{};
} // namespace startup::catalog
