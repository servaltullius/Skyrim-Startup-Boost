#ifdef TEST_STATIONARY
#include "Stationary.h"
#else
#include "Order.h"
#endif
#include <cassert>
#include <cstdio>
#include <random>
#include <limits>
#include <cstdint>

using Values = std::vector<std::unique_ptr<std::pair<int,int>>>;
using namespace startup::ties;
int main() {
#ifdef TEST_STATIONARY
    assert(!initialProjects);
    Values small;
    for (int i=0;i<10;++i) small.push_back(std::make_unique<std::pair<int,int>>(1,i));
    const auto read = [](const auto& x) { return x->first; };
    auto unscoped = refresh(small,111,read,false);
    assert(unscoped.executed==111 && !unscoped.predicted);
    {
        InitialProjects window;
        assert(initialProjects);
        { InitialProjects nested; assert(initialProjects); }
        assert(initialProjects);
    }
    assert(!initialProjects);
    InitialProjects window;
#else
    assert(power({1,1}, 2).empty());
    assert(power({0,3}, 1).empty());
    assert(power({1,2,0,4,3}, 5) == Order({2,0,1,4,3}));
    assert(power({1,2,0,4,3}, (std::numeric_limits<std::size_t>::max)()) == Order({0,1,2,4,3}));
#endif
    std::mt19937 rng(31347);
    const auto priority = [](const auto& x) { return x->first; };
    std::uint64_t trials{}, positions{}, avoided{}, cycled{}, fixed{}, fallback{};
    for (int round = 0; round < 1500; ++round) {
        int n = round < 170 ? round : rng()%320;
        int count = (round < 5) ? round : (round % 100 ? rng()%112 : 3200+rng()%700);
        Values original, audit, fast;
        for (int i = 0; i < n; ++i) {
            const int mode = round%6;
            int p = mode==0 ? 1 : mode==1 ? i : mode==2 ? (i<5 ? i : -1) : int(rng()%((round%30)+2))-6;
            if (mode == 4 && !(i%7)) p = (i%2) ? INT32_MAX : INT32_MIN;
            for (auto* out : {&original,&audit,&fast})
                out->push_back(std::make_unique<std::pair<int,int>>(p,i));
        }
        for (int k = 0; k < count; ++k)
            std::ranges::sort(original,[&](auto& a, auto& b) { return priority(a) > priority(b); });
        auto a = refresh(audit, count, priority, true);
        auto f = refresh(fast, count, priority, false);
#ifdef TEST_STATIONARY
        assert(!f.cycled && (!f.fallback || f.executed==count));
#endif
        assert(a.different==0 && a.predicted==f.predicted && a.executed==f.executed+f.predicted);
        for (int i=0;i<n;++i) {
            assert(original[i] && audit[i] && fast[i]);
            assert(*audit[i]==*original[i] && *fast[i]==*original[i]);
        }
        ++trials;
        positions+=n;
        avoided+=f.predicted;
        cycled+=f.cycled;
        fixed+=f.stable;
        fallback+=f.fallback;
    }
    std::printf("OK trials=%zu items=%zu equal-priority sorts saved=%zu permuted=%zu stationary=%zu fallback=%zu\n",
        trials, positions, avoided, cycled, fixed, fallback);
}
