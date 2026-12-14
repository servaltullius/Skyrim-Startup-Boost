#pragma once
#include <algorithm>
#include <cstddef>
#include <memory>
#include <vector>

namespace startup::ties {
// Only the data loader that entered InitDefaultProjects may batch work.
inline thread_local bool initialProjects{};
struct InitialProjects {
    bool saved{initialProjects};
    InitialProjects() noexcept { initialProjects=true; }
    ~InitialProjects() noexcept { initialProjects=saved; }
    InitialProjects(const InitialProjects&)=delete;
    InitialProjects& operator=(const InitialProjects&)=delete;
};

struct Report {
    std::size_t tied{}, stable{}, cycled{}, fallback{}, predicted{}, executed{}, entries{}, different{};
};

// Apply the same comparator and the same sort to the same vector under its lock.
// An unchanged sequence of priorities and owner pointers after three sorts is
// stationary for the deterministic MSVC release implementation used here.
// Every non-stationary tie executes all of its original sorts.
template<class T, class Priority>
Report refresh(std::vector<std::unique_ptr<T>>& items, std::size_t count, Priority priority, bool audit)
{
    Report r;
    if (items.size()<2 || !count) return r;
    const auto sort = [&] {
        std::ranges::sort(items,[&](const auto& l,const auto& h) { return priority(l)>priority(h); });
        ++r.executed;
    };
    const auto replay = [&] {
        while (r.executed < count) sort();
        return r;
    };
    if (!initialProjects) return replay();
    sort();
    if (count==1 || std::ranges::adjacent_find(items,[&](const auto& l,const auto& h) {
        return priority(l)==priority(h);
    })==items.end()) return r;
    if (count<=4) return replay();
    const auto n=items.size();
    struct Snapshot { const T* owner; int priority; };
    std::vector<Snapshot> saved;
    saved.reserve(n);
    for (const auto& item:items) saved.push_back({item.get(),priority(item)});
    const auto agrees=[&](std::size_t i) {
        return saved[i].owner==items[i].get() && saved[i].priority==priority(items[i]);
    };
    r.tied=1;
    for (int pass=0;pass<2;++pass) {
        sort();
        for (std::size_t i=0;i<n;++i) {
            if (!agrees(i)) {
                r.fallback=1;
                return replay();
            }
        }
    }
    r.predicted=count-r.executed;
    r.entries=n;
    r.stable=1;
    if (audit) {
        replay();
        for (std::size_t i=0;i<n;++i) if (!agrees(i)) ++r.different;
    }
    return r;
}
} // namespace startup::ties
