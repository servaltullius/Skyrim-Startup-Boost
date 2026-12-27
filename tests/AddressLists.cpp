// Compiled twice: with OLD_PLUGIN as a DLL with its own C runtime, like the old plugins, and as the program that loads it.
#ifdef OLD_PLUGIN
#include <Windows.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>

// Reads the list and copies it like the plugins that use versiondb.h.
struct Lists {
    std::map<unsigned long long, unsigned long long> byId, byOffset;
    bool load(const char* path) {
        std::ifstream file(path, std::ios::binary);
        if (!file.good()) return false;
        unsigned count{};
        file.read(reinterpret_cast<char*>(&count), sizeof count);
        for (unsigned i = 0; i < count; ++i) {
            unsigned entry[2]{};
            file.read(reinterpret_cast<char*>(entry), sizeof entry);
            byId[entry[0]] = entry[1];
            byOffset[entry[1]] = entry[0];
        }
        return true;
    }
};
static std::uint64_t look(Lists lists, unsigned id) { return lists.byId.find(id)->second; }
static std::uint64_t digest(const Lists& lists) {
    std::uint64_t sum = 14695981039346656037ull;
    for (const auto* map : {&lists.byId, &lists.byOffset})
        for (const auto& [from, to] : *map) sum = (sum ^ from ^ to << 20) * 1099511628211ull;
    return sum;
}
static Lists* stays;
extern "C" {
    __declspec(dllexport) std::uint64_t run(const char* path, int copies) {
        Lists lists;
        std::uint64_t sum{};
        if (!lists.load(path)) return 0;
        for (int i = 0; i < copies; ++i) sum = sum * 31 + look(lists, i + 1);
        return sum + digest(lists);
    }
    // Some plugins never give their maps back.
    __declspec(dllexport) std::uint64_t hold(const char* path) {
        stays = new Lists;
        return stays->load(path) ? digest(*stays) : 0;
    }
    __declspec(dllexport) std::uint64_t drop() {
        const auto sum = digest(*stays);
        delete stays;
        return sum;
    }
    __declspec(dllexport) void* block() { return std::memset(::operator new(48), 0x5a, 48); }
    __declspec(dllexport) void unblock(void* p) { ::operator delete(p); }
    __declspec(dllexport) void* zeroed() { return std::calloc(1, 48); }
    __declspec(dllexport) void* resized(void* p, std::size_t bytes) { return std::realloc(p, bytes); }
    __declspec(dllexport) std::size_t measured(void* p) { return _msize(p); }
}
#else
#include "../startup/lists/Lists.h"
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <process.h>
#include <string>
#include <thread>
#include <vector>
#pragma comment(lib, "user32.lib")

using namespace startup::suite;
using namespace startup::suite::AddressLists;
namespace fs = std::filesystem;

struct Plugin {
    HMODULE module;
    explicit Plugin(const fs::path& path) : module(LoadLibraryW(path.c_str())) {}
    template<class Result, class... Arguments>
    Result call(const char* name, Arguments... arguments) const {
        return reinterpret_cast<Result(*)(Arguments...)>(GetProcAddress(module, name))(arguments...);
    }
    std::uint64_t run(const char* path, int copies) const { return call<std::uint64_t>("run", path, copies); }
    std::uint64_t hold(const char* path) const { return call<std::uint64_t>("hold", path); }
    std::uint64_t drop() const { return call<std::uint64_t>("drop"); }
    void* block() const { return call<void*>("block"); }
    void unblock(void* p) const { call<void>("unblock", p); }
    // Whether the import table of the plugin holds another function now.
    bool wrapped(const char* name) const {
        ScopedImport import{name, nullptr};
        return import.locate(module, "KERNEL32.dll") && *import.slot != reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"KERNEL32.dll"), name));
    }
    int wrappers() const {
        int count{};
        for (const auto name : {"CreateFileW", "HeapAlloc", "HeapFree", "HeapReAlloc", "HeapSize"}) count += wrapped(name);
        return count;
    }
};
static double seconds(auto&& work) {
    const auto begin = std::chrono::steady_clock::now();
    work();
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - begin).count();
}

int wmain(int count, wchar_t** arguments) {
    if (count < 2) return 1;
    const bool audit = count == 3;
    const auto root = fs::temp_directory_path() / ("AddressLists-" + std::to_string(GetCurrentProcessId()));
    struct Clean {
        fs::path root, back{fs::current_path()};
        ~Clean() { std::error_code e; fs::current_path(back, e); fs::remove_all(root, e); }
    } clean{root};
    const auto folder = root / "Data/SKSE/Plugins";
    fs::create_directories(folder);
    fs::create_directories(root / "Other");
    const auto copy = [&](const char* name) { const auto to = folder / name; fs::copy_file(arguments[1], to); return to; };
    fs::copy_file(arguments[1], root / "Other/Else.dll");
    const auto program = fs::absolute(arguments[0]).wstring(), library = fs::absolute(arguments[1]).wstring();
    fs::current_path(root);
    const auto list = [&](const char* name, unsigned entries) {
        std::ofstream file(folder / name, std::ios::binary);
        file.write(reinterpret_cast<const char*>(&entries), sizeof entries);
        for (unsigned i = 0; i < entries; ++i) {
            const unsigned entry[]{i + 1, 0x1000 + (i ^ (i % 16 ? 0 : 0x100)) * 0x50};  // Most follow each other, as in the real file.
            file.write(reinterpret_cast<const char*>(entry), sizeof entry);
        }
    };
    list("versionlib-1-6-1170-0.bin", 20000);
    list("version-1-5-97-0.bin", 400000);
    constexpr auto small = "Data\\SKSE\\Plugins\\versionlib-1-6-1170-0.bin", large = "Data\\SKSE\\Plugins\\version-1-5-97-0.bin";

    const Plugin before(copy("Before.dll"));
    if (!before.module) return 2;
    const auto expected = before.run(small, 3), whole = before.run(large, 6), held = before.hold(small);
    if (!expected || !whole || !held || before.drop() != held) return 2;

    // One build of a plugin differs from another one by its code, wherever Windows loads it.
    const auto build = ImageKey::of(before.module);
    {
        const auto same = copy("Same.dll"), changed = copy("Changed.dll");
        const auto header = IMAGE_FIRST_SECTION(reinterpret_cast<IMAGE_NT_HEADERS64*>(
            reinterpret_cast<char*>(before.module) + reinterpret_cast<IMAGE_DOS_HEADER*>(before.module)->e_lfanew));
        std::fstream file(changed, std::ios::in | std::ios::out | std::ios::binary);
        file.seekp(header->PointerToRawData + header->Misc.VirtualSize - 1);
        file.put(0x5a);
        file.close();
        const auto key = [](const fs::path& p) { return ImageKey::of(LoadLibraryExW(p.c_str(), nullptr, DONT_RESOLVE_DLL_REFERENCES)); };
        const auto other = key(changed);
        if (!build.code || !(key(same) == build) || other == build || other.time != build.time || other.size != build.size ||
            other.in({&build, 1}) || !build.in({&build, 1}) || ImageKey::of(nullptr).code) return 23;
        // Only a build that may be in the list has its code read.
        const auto unread = ImageKey::of(before.module, {});
        if (!(ImageKey::of(before.module, {&other, 1}) == build) || unread.code || unread.time != build.time || unread.size != build.size) return 23;
    }

    if (!install(audit) || before.wrappers()) return 3;
    // An audit watches a build that is not in the list.
    if (!audit) watched = {&build, 1};
    const Plugin outside(root / "Other/Else.dll"), newer(copy("New.dll"));
    // Only the way that versiondb.h writes the path shows such a plugin.
    if (outside.wrappers() || newer.wrappers() != 1 || newer.run("Data/SKSE/Plugins/versionlib-1-6-1170-0.bin", 3) != expected || newer.wrappers() != 1) return 4;

    const Plugin old(copy("Old.dll"));
    {
        // Another mod changes the code before the plugin reads the list.
        const auto section = IMAGE_FIRST_SECTION(reinterpret_cast<IMAGE_NT_HEADERS64*>(
            reinterpret_cast<char*>(old.module) + reinterpret_cast<IMAGE_DOS_HEADER*>(old.module)->e_lfanew));
        const std::span code{reinterpret_cast<unsigned char*>(old.module) + section->VirtualAddress, section->Misc.VirtualSize};
        const auto unused = std::ranges::search_n(code, 4, 0xcc);  // Between two functions.
        DWORD protection;
        if (unused.empty() || !VirtualProtect(unused.data(), 1, PAGE_EXECUTE_READWRITE, &protection)) return 29;
        unused[0] = 0x90;
        VirtualProtect(unused.data(), 1, protection, &protection);
        if (ImageKey::of(old.module) == build) return 29;
    }
    if (old.wrappers() != 1 || old.run(small, 3) != expected || old.wrappers() != 5) return 5;

    if (audit) {
        // Every block is one of the heap, and it shows when somebody else frees one.
        const auto kept = old.block(), given = old.block(), back = old.block(), grown = old.call<void*>("resized", old.block(), std::size_t{400});
        if (nodes.contains(kept) || !HeapFree(heap, 0, given)) return 30;
        const auto s = restore();
        std::thread([&] { old.unblock(back); }).join();
        const auto w = watch->finish();
        old.unblock(grown);
        if (s.taken || s.held || s.users != 1 || w.seen < 160'000 || w.held != 2 || w.different != 1) {
            std::printf("taken %llu users %llu seen %llu held %llu different %llu\n", s.taken, s.users, w.seen, w.held, w.different);
            return 31;
        }
        old.unblock(kept);
        return old.run(small, 3) == expected ? 0 : 32;
    }

    // What the plugin does with a block that is not of the heap.
    const auto filled = [](const void* p) {
        const auto bytes = static_cast<const unsigned char*>(p);
        return std::all_of(bytes, bytes + 48, [](auto b) { return b == 0x5a; });
    };
    const auto first = old.block();
    if (!nodes.contains(first) || reinterpret_cast<std::uintptr_t>(first) % 16 || old.call<std::size_t>("measured", first) != 48) return 6;
    for (const std::size_t bytes : {20, 48, 1, 47, 48})
        if (old.call<void*>("resized", first, bytes) != first || !filled(first) || old.call<std::size_t>("measured", first) != bytes) return 7;
    const auto grown = old.call<void*>("resized", first, std::size_t{400});
    if (nodes.contains(grown) || !filled(grown) || HeapSize(heap, 0, grown) != 400) return 8;
    old.unblock(grown);
    // What a shorter block had behind its end is gone, and Windows clears it on request.
    const auto shorter = static_cast<char*>(old.call<void*>("resized", old.block(), std::size_t{20}));
    if (reallocate(heap, HEAP_REALLOC_IN_PLACE_ONLY, shorter, 100) || measure(heap, 0, shorter) != 20) return 24;
    const auto cleared = [](const char* p, int from, int to) { return p[from - 1] == 0x5a && std::all_of(p + from, p + to, [](char c) { return !c; }); };
    if (reallocate(heap, HEAP_ZERO_MEMORY, shorter, 40) != shorter || measure(heap, 0, shorter) != 40 || !cleared(shorter, 20, 40)) return 25;
    std::memset(shorter + 20, 0x5a, 28);
    const auto longer = static_cast<char*>(reallocate(heap, HEAP_ZERO_MEMORY, reallocate(heap, 0, shorter, 30), 90));
    if (nodes.contains(longer) || !cleared(longer, 30, 90)) return 26;
    old.unblock(longer);
    const auto zeroed = old.call<void*>("zeroed");
    if (nodes.contains(zeroed) || std::any_of(static_cast<char*>(zeroed), static_cast<char*>(zeroed) + 48, [](auto b) { return b; })) return 9;
    old.unblock(zeroed);
    const auto foreign = HeapAlloc(heap, 0, 48);
    old.unblock(foreign);

    // No two entries share memory, also when chunks are used again.
    {
        std::vector<std::uint64_t*> blocks;
        for (int round = 0; round < 3; ++round) {
            const auto add = [&](auto& all, std::uint64_t* block) {
                if (old.call<std::size_t>("measured", static_cast<void*>(block)) != 48) std::exit(27);
                all.push_back(block);
                std::fill_n(block, 6, all.size());
            };
            for (int i = 0; i < 60000; ++i) add(blocks, static_cast<std::uint64_t*>(old.block()));
            for (std::size_t i = 0; i < blocks.size(); ++i)
                if (!nodes.contains(blocks[i]) || !std::all_of(blocks[i], blocks[i] + 6, [&](auto v) { return v == i + 1; })) return 10;
            std::vector<std::uint64_t*> rest;
            for (std::size_t i = 0; i < blocks.size(); ++i) {
                if (i / 30000 % 2) old.unblock(old.call<void*>("resized", static_cast<void*>(blocks[i]), i % 48 + 1));
                else add(rest, blocks[i]);
            }
            blocks = std::move(rest);
        }
        for (const auto block : blocks) old.unblock(block);
    }
    // Another thread gets blocks of the heap. What it frees is not used again.
    void* theirs{};
    const auto mine = old.block();
    std::thread([&] { theirs = old.block(); old.unblock(mine); }).join();
    if (nodes.contains(theirs)) return 11;
    old.unblock(theirs);
    for (int i = 0; i < 100000; ++i) if (old.block() == mine) return 12;

    // SKSE unloads a plugin that does not fit.
    {
        const Plugin gone(copy("Gone.dll"));
        if (gone.run(small, 3) != expected || gone.wrappers() != 5) return 13;
        // The plugin before it only gives blocks back.
        if (old.wrapped("HeapAlloc") || !old.wrapped("HeapFree") || nodes.contains(old.block())) return 14;
        FreeLibrary(gone.module);
        if (GetModuleHandleW(L"Gone.dll")) return 15;
    }

    // A build that no audit has watched keeps the process heap.
    {
        const ImageKey another{build.time, build.size, build.code ^ 1};
        watched = {&another, 1};
        const Plugin stranger(copy("Stranger.dll"));
        if (stranger.run(small, 3) != expected || stranger.run(small, 3) != expected || stranger.wrappers() != 1 || nodes.contains(stranger.block())) return 28;
        watched = {&build, 1};
    }

    double slow{}, fast{};
    const Plugin quick(copy("Quick.dll"));
    for (int i = 0; i < 3; ++i) {
        slow += seconds([&] { if (before.run(large, 6) != whole) std::exit(16); });
        fast += seconds([&] { if (quick.run(large, 6) != whole) std::exit(17); });
    }
    if (quick.hold(small) != held) return 18;

    const auto s = restore();
    int readers{};
    plugins.readers([&](const std::wstring& name, const ImageKey& key) { readers += key == build && (name == L"Old.dll" || name == L"Quick.dll" || name == L"Stranger.dll"); });
    if (s.plugins != 4 || s.users != 3 || s.others != 1 || readers != 3 || s.lists != 8 || s.kept || s.taken < 16'000'000 || s.held != 100'001 + 40'002) {
        std::printf("plugins %llu users %llu others %llu readers %d lists %llu kept %d taken %llu held %llu\n", s.plugins, s.users, s.others, readers, s.lists, s.kept, s.taken, s.held);
        return 19;
    }
    // The plugins can still give back what they hold.
    if (newer.wrappers() || quick.wrappers() != 3 || quick.wrapped("HeapAlloc") || quick.wrapped("CreateFileW")) return 20;
    if (quick.drop() != held || quick.run(small, 3) != expected || old.run(small, 3) != expected) return 21;
    if (Plugin(copy("Later.dll")).wrappers() || !HeapValidate(heap, 0, nullptr)) return 22;

    const auto audited = _wspawnl(_P_WAIT, program.c_str(), (L'"' + program + L'"').c_str(), (L'"' + library + L'"').c_str(), L"audit", nullptr);
    if (audited) return static_cast<int>(audited);
    std::printf("PASS address lists: old, new and unknown plugins, every heap call, changed sizes, an unloaded plugin, a held list, two threads, an audit, %.0f ms instead of %.0f ms\n",
                fast / 3 * 1000, slow / 3 * 1000);
}
#endif
