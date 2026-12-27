// Compiled twice: with PLUGIN as a DLL with its own C runtime, like the plugins that it stands for, and as the program that loads it.
#ifdef PLUGIN
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <unordered_map>
#include <vector>

using Tree = std::map<std::string, std::vector<std::string>>;
static Tree make(unsigned seed, unsigned count) {
    Tree tree;
    std::unordered_map<std::string, unsigned> seen;
    for (unsigned i = 0; i < count; ++i) {
        const auto n = (i * 2654435761u + seed) >> 7;
        auto path = "textures/armor/set" + std::to_string(n % 997) + '/' + std::string(n % 90, static_cast<char>('a' + n % 26));
        for (auto& c : path) c = c == '/' ? '\\' : c;
        ++seen[path];
        auto& list = tree[path.substr(0, path.rfind('\\'))];
        list.push_back(path + std::to_string(i));
        if (n % 5 == 0) list.erase(list.begin());
        if (n % 311 == 0) tree.erase(tree.begin());
    }
    tree["count"].push_back(std::to_string(seen.size()));
    return tree;
}
static std::uint64_t digest(const Tree& tree) {
    std::uint64_t sum = 14695981039346656037ull;
    const auto add = [&](const std::string& s) { for (const auto c : s) sum = (sum ^ static_cast<unsigned char>(c)) * 1099511628211ull; };
    for (const auto& [name, list] : tree) {
        add(name);
        for (const auto& s : list) add(s);
    }
    return sum;
}
static Tree* stays;
#define EXPORT extern "C" __declspec(dllexport)
EXPORT std::uint64_t run(unsigned seed, unsigned count) { return digest(make(seed, count)); }
EXPORT std::uint64_t hold(unsigned count) { stays = new Tree(make(7, count)); return digest(*stays); }
EXPORT std::uint64_t drop() { const auto sum = digest(*stays); delete stays; return sum; }
EXPORT void* block(std::size_t bytes) { return std::malloc(bytes); }
EXPORT void unblock(void* p) { std::free(p); }
EXPORT void* zeroed(std::size_t bytes) { return std::calloc(1, bytes); }
EXPORT void* resized(void* p, std::size_t bytes) { return std::realloc(p, bytes); }
EXPORT void* cleared(void* p, std::size_t bytes) { return _recalloc(p, 1, bytes); }
EXPORT std::size_t measured(void* p) { return _msize(p); }
EXPORT int stale() {
    volatile auto p = static_cast<unsigned char*>(std::malloc(64));
    std::memset(p, 0x11, 64);
    std::free(p);
    return p[40];
}
#else
#include "../startup/memory/Heap.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <process.h>
#include <string>
#include <thread>
#include <vector>

using namespace startup::suite::PluginMemory;
#define CHECK(x) do { if (!(x)) { std::printf("FAIL line %d\n", __LINE__); std::exit(1); } } while (false)

struct Library {
    HMODULE module;
    template<class Result, class... Arguments>
    Result call(const char* name, Arguments... arguments) const {
        return reinterpret_cast<Result(*)(Arguments...)>(GetProcAddress(module, name))(arguments...);
    }
    std::uint64_t run(unsigned seed, unsigned count) const { return call<std::uint64_t>("run", seed, count); }
    unsigned char* block(std::size_t bytes) const { return static_cast<unsigned char*>(call<void*>("block", bytes)); }
    void unblock(void* p) const { call<void>("unblock", p); }
    unsigned char* resized(void* p, std::size_t bytes) const { return static_cast<unsigned char*>(call<void*>("resized", p, bytes)); }
    std::size_t measured(void* p) const { return call<std::size_t>("measured", p); }
    int wrappers() const {
        int count{};
        for (const auto name : {"HeapAlloc", "HeapFree", "HeapReAlloc", "HeapSize"}) {
            startup::suite::ScopedImport import{name, nullptr};
            CHECK(import.locate(module, "KERNEL32.dll"));
            count += *import.slot != reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"KERNEL32.dll"), name));
        }
        return count;
    }
};
static bool filled(const unsigned char* p, std::size_t bytes, int value) {
    return std::all_of(p, p + bytes, [=](auto b) { return b == value; });
}
static bool committed(const void* p) {
    MEMORY_BASIC_INFORMATION info;
    return VirtualQuery(p, &info, sizeof info) && info.State == MEM_COMMIT;
}
static double seconds(auto&& work) {
    const auto start = std::chrono::steady_clock::now();
    work();
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
}

// After an end the thread that had the blocks leaves them alone, wherever the end met it.
static void ends() {
    static std::atomic_uint64_t uses;
    std::atomic_bool stop{};
    std::atomic<DWORD> id{};
    std::thread user([&] {
        id = GetCurrentThreadId();
        while (!stop.load(std::memory_order_relaxed))
            if (const Turn turn; turn) {
                uses.fetch_add(1, std::memory_order_relaxed);
                if (uses.load(std::memory_order_relaxed) % 4 == 0) for (int k = 0; k < 40; ++k) YieldProcessor();
                uses.fetch_add(1, std::memory_order_relaxed);
            }
    });
    while (!id) Sleep(0);
    const auto thread = user.native_handle();
    int outside{}, within{};
    for (int i = 0; i < 40'000; ++i) {
        const auto before = uses.load();
        owner = id.load();
        while (uses.load() == before) YieldProcessor();
        // Stopped at any instruction. An end waits for a turn, so then the thread has to go on.
        CONTEXT context{};
        context.ContextFlags = CONTEXT_CONTROL;
        CHECK(SuspendThread(thread) != DWORD(-1) && GetThreadContext(thread, &context));
        const bool busy = inside;
        ++(busy ? within : outside);
        if (busy) CHECK(ResumeThread(thread) == 1);
        end();
        const auto after = uses.load();
        if (!busy) CHECK(ResumeThread(thread) == 1);
        for (int k = 0; k < 100; ++k) YieldProcessor();
        CHECK(uses.load() == after);
    }
    CHECK(outside > 100 && within > 100);
    stop = true;
    user.join();
}

static int audit(const Library& mod) {
    const auto expected = mod.run(1, 20000);
    CHECK(begin(true));
    Plugin plugin;
    CHECK(plugin.attach(mod.module) && mod.run(1, 20000) == expected);
    CHECK(mod.call<int>("stale") == 0xdd);
    const auto kept = mod.block(48), back = mod.block(48), moved = mod.resized(mod.block(48), 700);
    CHECK(!blocks.contains(kept));
    std::thread([&] { mod.unblock(back); mod.unblock(mod.block(48)); }).join();
    // Somebody else frees two blocks. The plugin gets the place of the first one again.
    std::vector<unsigned char*> more;
    more.reserve(100'000);
    const auto given = mod.block(48), last = mod.block(48);
    CHECK(HeapFree(heap, 0, given));
    do CHECK(more.size() < more.capacity()); while (more.emplace_back(mod.block(48)) != given);
    for (const auto p : more) mod.unblock(p);
    const auto s = end();
    CHECK(!s.taken && !s.held && !plugin.detach(false) && !mod.wrappers());
    CHECK(HeapFree(heap, 0, last));
    const auto w = watch->finish();
    CHECK(w.seen > 100'000 && w.held == 2 && w.different == 2);
    mod.unblock(kept);
    mod.unblock(moved);
    return 0;
}

// The thread that loads the data.
static void load(const Library& mod, Plugin& plugin, std::atomic_int& stage, std::uint64_t whole, std::vector<unsigned char*>& left) {
    CHECK(begin(false));
    CHECK(plugin.attach(mod.module) && mod.wrappers() == 4);

    // Every size keeps its exact number of bytes, also after a change of the size.
    for (std::size_t n = 1; n <= Blocks::largest + 40; ++n) {
        auto p = mod.block(n);
        CHECK(blocks.contains(p) == (n <= Blocks::largest) && !(reinterpret_cast<std::uintptr_t>(p) % 16) && mod.measured(p) == n);
        std::memset(p, 0x5a, n);
        for (const std::size_t next : {n + 1, n + 9, n + 90, n / 2 + 1, n + 3}) {
            const auto before = mod.measured(p);
            p = mod.resized(p, next);
            CHECK(mod.measured(p) == next && filled(p, (std::min)(before, next), 0x5a));
            std::memset(p, 0x5a, next);
        }
        const auto before = mod.measured(p);
        for (const std::size_t next : {before + 5, before + 60}) {
            const auto had = mod.measured(p);
            p = static_cast<unsigned char*>(mod.call<void*>("cleared", static_cast<void*>(p), next));
            CHECK(mod.measured(p) == next && filled(p, before, 0x5a) && filled(p + before, next - before, 0) && had < next);
        }
        mod.unblock(p);
        const auto z = static_cast<unsigned char*>(mod.call<void*>("zeroed", n));
        CHECK(!blocks.contains(z) && filled(z, n, 0));
        mod.unblock(z);
    }
    mod.unblock(nullptr);
    mod.unblock(HeapAlloc(heap, 0, 48));
    CHECK(!reallocate(heap, HEAP_REALLOC_IN_PLACE_ONLY, left.emplace_back(mod.block(20)), 100));
    const auto grown = static_cast<unsigned char*>(reallocate(heap, HEAP_ZERO_MEMORY, left.back(), 30));
    CHECK(grown == left.back() && filled(grown + 20, 10, 0));

    // No two blocks share memory, also when they are used again.
    struct Own { unsigned char* p; std::size_t bytes; int value; };
    std::vector<Own> all;
    for (unsigned round = 0, i = 0; round < 4; ++round) {
        for (unsigned k = 0; k < 40000; ++k, ++i) {
            const std::size_t bytes = 1 + i * 37 % 512;
            all.push_back({mod.block(bytes), bytes, static_cast<int>(i % 251)});
            CHECK(blocks.contains(all.back().p));
            std::memset(all.back().p, all.back().value, bytes);
        }
        for (const auto& own : all) CHECK(filled(own.p, own.bytes, own.value) && mod.measured(own.p) == own.bytes);
        std::erase_if(all, [&](const Own& own) { const bool out = own.value % 2 == int(round % 2); if (out) mod.unblock(own.p); return out; });
    }
    for (const auto& own : all) mod.unblock(own.p);

    // Another thread gets blocks of the heap. What it frees is not used again.
    const auto mine = mod.block(300);
    std::thread([&] { const auto p = mod.block(300); CHECK(!blocks.contains(p)); mod.unblock(p); mod.unblock(mine); }).join();
    for (int k = 0; k < 2000; ++k) CHECK(left.emplace_back(mod.block(300)) != mine);

    CHECK(mod.call<std::uint64_t>("hold", 20000u) == mod.run(7, 20000));
    stage = 1;
    // The main thread ends it somewhere in here.
    while (stage != 2) CHECK(mod.run(1, 3000) == whole);
    CHECK(mod.run(1, 3000) == whole && !blocks.contains(mod.block(48)));
}

int wmain(int count, wchar_t** arguments) {
    if (count < 2) return 1;
    const Library mod{LoadLibraryW(arguments[1])};
    CHECK(mod.module && !mod.wrappers());
    if (count == 3) return audit(mod);
    const auto whole = mod.run(1, 3000);
    const auto slow = seconds([&] { for (int i = 0; i < 6; ++i) mod.run(5, 60000); });

    // Not every library imports the four functions. This program does, and HeapValidate too.
    Plugin other;
    CHECK(!other.attach(GetModuleHandleW(L"ucrtbase.dll")) && !other.attach(GetModuleHandleW(nullptr)));
    ends();
    Plugin plugin;
    std::atomic_int stage{};
    std::vector<unsigned char*> left;
    double fast{};
    std::thread loader([&] { load(mod, plugin, stage, whole, left); });
    while (stage != 1) Sleep(1);
    Sleep(30);
    const auto s = end();
    stage = 2;
    loader.join();
    CHECK(s.taken > 300'000 && s.held > 15'000 && s.committed >= s.held * 16);
    CHECK(!plugin.detach(true) && mod.wrappers() == 3);

    // Runs in use stay. The last block of a run gives it back, whoever frees it.
    CHECK(std::all_of(left.begin(), left.end(), committed));
    const auto half = left.begin() + left.size() / 2;
    std::thread first([&] { std::for_each(left.begin(), half, [&](auto p) { mod.unblock(p); }); });
    std::for_each(half, left.end(), [&](auto p) { mod.unblock(p); });
    first.join();
    CHECK(mod.call<std::uint64_t>("drop") == mod.run(7, 20000));
    CHECK(std::none_of(left.begin(), left.end(), committed) && HeapValidate(heap, 0, nullptr));
    MEMORY_BASIC_INFORMATION info;
    CHECK(VirtualQuery(reinterpret_cast<void*>(reinterpret_cast<std::uintptr_t>(left[0]) & ~std::uintptr_t{0xffff}), &info, sizeof info) && info.State == MEM_RESERVE);

    // The time, on a second set of blocks.
    {
        static Blocks more;
        CHECK(more.reserve());
        std::vector<void*> kept(300000);
        const auto churn = [&](auto&& take, auto&& give) {
            return seconds([&] { for (int round = 0; round < 6; ++round) { for (std::size_t i = 0; i < kept.size(); ++i) { give(take(i * 7 % 200)); kept[i] = take(i * 13 % 300); } for (const auto p : kept) give(p); } });
        };
        const auto native = churn([](std::size_t n) { return HeapAlloc(heap, 0, n); }, [](void* p) { HeapFree(heap, 0, p); });
        fast = churn([&](std::size_t n) { return more.take(n); }, [&](void* p) { more.give(p); });
        CHECK(!more.finish());
        std::printf("blocks %.0f ms instead of %.0f ms, a plugin in the heap %.0f ms\n", fast * 1000, native * 1000, slow * 1000);
    }

    const std::wstring program = arguments[0], library = arguments[1];
    CHECK(!_wspawnl(_P_WAIT, program.c_str(), (L'"' + program + L'"').c_str(), (L'"' + library + L'"').c_str(), L"audit", nullptr));
    std::puts("PASS plugin memory: every size, changed sizes, reuse, other threads, an end while it works, blocks that stay, an audit");
}
#endif
