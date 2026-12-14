#pragma once
#include <algorithm>
#include <cstddef>
#include <memory>
#include <numeric>
#include <unordered_map>
#include <vector>

namespace startup::ties {
using Order = std::vector<std::size_t>;

// p[i] is the source of the element at destination i. Decompose the
// permutation into cycles and move along each cycle by n places.
inline Order power(const Order& p, std::size_t n)
{
    Order out(p.size(), p.size());
    Order cycle;
    for (std::size_t i = 0; i < p.size(); ++i) {
        if (out[i] != p.size()) continue;
        cycle.clear();
        for (auto k = i;;) {
            if (k >= p.size() || out[k] != p.size()) return {};
            out[k] = k;
            cycle.push_back(k);
            k = p[k];
            if (k == i) break;
        }
        const auto stride = n % cycle.size();
        for (std::size_t j = 0; j < cycle.size(); ++j)
            out[cycle[j]] = cycle[(j + stride) % cycle.size()];
    }
    return out;
}

struct Report {
    std::size_t tied{}, stable{}, cycled{}, fallback{}, predicted{}, executed{}, entries{}, different{};
};

// Runs on the same vector with exactly the same comparator as the old loop.
// The caller must maintain the write lock and immutable priorities throughout.
// Test both the priority vector and a second transition before any shortcut.
template<class T, class Priority>
Report refresh(std::vector<std::unique_ptr<T>>& items, std::size_t count, Priority priority, bool audit)
{
    Report r;
    if (items.size() < 2 || !count) return r;
    const auto sort = [&] {
        std::ranges::sort(items, [&](const auto& l, const auto& h) { return priority(l) > priority(h); });
        ++r.executed;
    };
    const auto replay = [&] {
        while (r.executed < count) sort();
        return r;
    };
    sort();
    if (count == 1 || std::ranges::adjacent_find(items, [&](const auto& l, const auto& h) {
        return priority(l) == priority(h);
    }) == items.end()) return r;
    r.tied = 1;
    if (count <= 4) return replay();
    const auto fallback = [&] {
        ++r.fallback;
        return replay();
    };
    const auto n = items.size();
    std::vector<T*> one(n), two(n);
    std::vector<int> keys(n);
    for (std::size_t i=0; i<n; ++i) {
        one[i] = items[i].get();
        keys[i] = priority(items[i]);
    }
    sort();
    bool fixed = true;
    for (std::size_t i=0; i<n; ++i) {
        two[i] = items[i].get();
        if (keys[i] != priority(items[i])) return fallback();
        if (one[i] != two[i]) fixed = false;
    }
    Order p;
    if (!fixed) {
        std::unordered_map<T*, std::size_t> old;
        old.reserve(n);
        for (std::size_t i=0; i<n; ++i)
            if (!old.emplace(one[i],i).second) return fallback();
        p.resize(n);
        for (std::size_t i=0; i<n; ++i) {
            const auto it = old.find(two[i]);
            if (it == old.end() || keys[i] != keys[it->second]) return fallback();
            p[i] = it->second;
        }
    }
    sort();
    for (std::size_t i=0; i<n; ++i) {
        if (two[fixed ? i : p[i]] != items[i].get() || keys[i] != priority(items[i]))
            return fallback();
    }
    const auto left = count - r.executed;
    if (!fixed) {
        p = power(p, left);
        if (p.size() != n) return fallback();
    }
    r.predicted = left;
    r.entries = n;
    if (fixed) r.stable = 1;
    else r.cycled = 1;
    if (audit) {
        for (std::size_t i=0; i<n; ++i) one[i] = items[fixed ? i : p[i]].get();
        replay();
        for (std::size_t i=0; i<n; ++i)
            if (one[i] != items[i].get() || keys[i] != priority(items[i])) ++r.different;
    } else if (!fixed) {
        // All potentially throwing allocations are complete before ownership changes.
        std::vector<std::unique_ptr<T>> out(n);
        for (std::size_t i=0; i<n; ++i) out[i] = std::move(items[p[i]]);
        for (std::size_t i=0; i<n; ++i) items[i] = std::move(out[i]);
    }
    return r;
}
} // namespace startup::ties
