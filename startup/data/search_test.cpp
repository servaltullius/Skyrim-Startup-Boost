// SPDX-License-Identifier: GPL-3.0-or-later
#include "../src/LargeRefCore.h"
#include <windows.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <random>

using namespace loadaccel;
using U = std::uint32_t;
using E = LargeRefMap::Entry;

__declspec(noinline) bool scalar(const LargeRefData& world, U id)
{
    auto test = [id](U x) { return x == id; };
    return WalkMap(world.filtered, test) || WalkMap(world.full, test);
}

int main()
{
    SYSTEM_INFO system{};
    GetSystemInfo(&system);
    const auto size = system.dwPageSize;
    auto* page = static_cast<char*>(VirtualAlloc(nullptr, 2 * size, MEM_RESERVE, PAGE_NOACCESS));
    if (!page || !VirtualAlloc(page, size, MEM_COMMIT, PAGE_READWRITE)) return 2;
    auto* end = reinterpret_cast<U*>(page + size);
    unsigned checks = 0;
    std::mt19937 rng(43);
    LargeRefData world{};
    E entries[6]{};
    world.filtered = { {}, 3, {}, entries };
    world.full = { {}, 3, {}, entries + 3 };
    auto check = [&](U id) {
        if (scalar(world, id) != Occurs(world, id)) std::abort();
        ++checks;
    };
    // An empty slot may contain an invalid value. A live slot may be null.
    entries[0].value = end;
    entries[1].next = entries;
    for (int which : { 2, 5 }) {
        auto& e = entries[which];
        e.next = entries;
        for (U n = 0; n < size / sizeof(U); ++n) {
            U* p = end - n - 1;
            e.value = p;
            *p = n;
            for (U k = 1; k <= n; ++k) p[k] = 1 + k;
            check(0);
            check(0xffffffffu);
            for (U k = 1; k <= n; ++k) check(p[k]);
            if (n) {
                p[1] = 0;
                check(0);
                p[n] = 0xffffffffu;
                check(0xffffffffu);
                p[n] = 1;
                check(0xffffffffu);
            }
        }
        e = {};
    }
    if (!VirtualFree(page, 0, MEM_RELEASE)) return 3;
    world = {};
    check(0);
    std::vector<E> cells(32768);
    std::vector<std::vector<U>> lists(cells.size());
    world.filtered = { {}, 16384, {}, cells.data() };
    world.full = { {}, 16384, {}, cells.data() + 16384 };
    for (size_t i = 0; i < cells.size(); ++i) {
        if (rng() % 100 >= 52) continue;
        const U n = rng() % 43;
        lists[i].push_back(n);
        for (U j = 0; j < n; ++j) lists[i].push_back(rng() & 0x7fffffff);
        cells[i] = { 0, 0, lists[i].data(), cells.data() };
    }
    std::shuffle(cells.begin(), cells.end(), rng);
    for (const auto& list : lists) {
        if (list.size() > 1 && rng() % 19 == 0) check(list.back());
    }
    std::printf("checked %u (guard page, mutations, sparse maps), AVX512F=%d\n", checks, verified_search::enabled());
    for (auto fn : { &scalar, &Occurs, &Occurs, &scalar }) {
        const auto start = std::chrono::steady_clock::now();
        for (U i = 0; i < 1200; ++i) if (fn(world, 0x80000000u + i)) return 4;
        const auto elapsed = std::chrono::duration<double>(std::chrono::steady_clock::now() - start);
        std::printf("%s %.4f s\n", fn == &scalar ? "original" : "selected", elapsed.count());
    }
}
