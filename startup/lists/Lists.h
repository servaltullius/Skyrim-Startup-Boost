#pragma once
#include "Nodes.h"
#include "../suite/ImageKey.h"
#include "../suite/ScopedImport.h"
#include <winternl.h>
#include <intrin.h>
#include <atomic>
#include <list>
#include <mutex>
#include <span>
#include <string>
#include <string_view>
#include <unordered_set>

namespace startup::suite::AddressLists {
    // Plugins built with versiondb.h, the first header of the Address Library, read its whole
    // file into two std::map, and some copy both maps for every address that they look up. Each
    // copy is hundreds of thousands of small blocks of the process heap. While SKSE loads such a
    // plugin, blocks of that size come from memory of their own. These plugins bring their own
    // C runtime, so all that they do with a block goes through the four heap functions here.
    // Nothing in a plugin proves that it never lets another DLL free such a block. So only the
    // builds that an audit has watched get this memory, and an audit watches every build.
    inline std::span<const ImageKey> watched;
    inline std::atomic<DWORD> owner;  // The thread that loads the plugins, until all of them are loaded.
    inline HANDLE heap;
    inline Nodes nodes;
    inline std::uint64_t taken;
    inline bool loading() noexcept { return GetCurrentThreadId() == owner.load(std::memory_order_relaxed); }

    // An audit leaves the blocks in the process heap and looks whether the plugin is
    // the only one that frees them.
    class Watch {
        std::mutex lock;
        std::unordered_set<void*> blocks;
        std::uint64_t seen{};

    public:
        void add(void* block) {
            std::lock_guard guard(lock);
            blocks.insert(block);
            ++seen;
        }
        void remove(void* block) {
            std::lock_guard guard(lock);
            blocks.erase(block);
        }
        struct Result { std::uint64_t seen, held, different; };
        Result finish() {
            std::lock_guard guard(lock);
            Result result{seen, blocks.size(), 0};
            for (const auto block : blocks)
                result.different += !HeapValidate(heap, 0, block) || HeapSize(heap, 0, block) != Nodes::size;
            blocks.clear();
            return result;
        }
    };
    inline Watch* watch;  // Only in an audit.

    inline LPVOID WINAPI allocate(HANDLE from, DWORD flags, SIZE_T bytes) {
        const bool node = bytes == Nodes::size && !flags && from == heap && loading();
        if (node && !watch)
            if (const auto block = nodes.take()) {
                ++taken;
                return block;
            }
        const auto block = HeapAlloc(from, flags, bytes);
        if (node && watch && block) watch->add(block);
        return block;
    }
    inline BOOL WINAPI release(HANDLE from, DWORD flags, LPVOID block) {
        if (nodes.contains(block)) {
            // What another thread frees, or somebody after the load, stays unused.
            if (loading()) nodes.give(block);
            return TRUE;
        }
        if (watch) watch->remove(block);
        return HeapFree(from, flags, block);
    }
    inline LPVOID WINAPI reallocate(HANDLE from, DWORD flags, LPVOID block, SIZE_T bytes) {
        if (nodes.contains(block)) {
            const auto before = nodes.length(block);
            if (nodes.resize(block, bytes)) {
                if (flags & HEAP_ZERO_MEMORY && bytes > before) std::memset(static_cast<char*>(block) + before, 0, bytes - before);
                return block;
            }
            if (flags & HEAP_REALLOC_IN_PLACE_ONLY) return nullptr;
            const auto larger = HeapAlloc(from, flags & HEAP_ZERO_MEMORY, bytes);
            if (larger) {
                std::memcpy(larger, block, before);
                release(from, 0, block);
            }
            return larger;
        }
        if (watch) watch->remove(block);
        return HeapReAlloc(from, flags, block, bytes);
    }
    inline SIZE_T WINAPI measure(HANDLE from, DWORD flags, LPCVOID block) {
        return nodes.contains(block) ? nodes.length(block) : HeapSize(from, flags, block);
    }
    inline HANDLE WINAPI open(LPCWSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                              DWORD disposition, DWORD flags, HANDLE model);

    class Plugins {
        enum Call { opens, releases, reallocates, measures, allocates, calls };
        struct Plugin {
            std::uintptr_t base;
            std::size_t size;
            std::wstring name;
            ScopedImport call[calls];
            ImageKey key;
            bool reader{};  // It read the list.
            // Nothing here calls the loader. Another thread can hold its lock and wait for ours.
            bool attach(Call i) { return call[i].locate(reinterpret_cast<HMODULE>(base), "KERNEL32.dll") && call[i].change(true); }
            bool detach(Call i) { return !call[i].attached || call[i].change(false); }
        };
        ScopedImport originals[calls]{
            {"CreateFileW", reinterpret_cast<void*>(&open)},
            {"HeapFree", reinterpret_cast<void*>(&release)},
            {"HeapReAlloc", reinterpret_cast<void*>(&reallocate)},
            {"HeapSize", reinterpret_cast<void*>(&measure)},
            {"HeapAlloc", reinterpret_cast<void*>(&allocate)}
        };
        std::mutex lock;
        std::list<Plugin> all;
        std::uint64_t lists{}, users{}, others{};

    public:
        void begin() noexcept {
            const auto kernel = GetModuleHandleW(L"KERNEL32.dll");
            for (auto& call : originals) call.original = reinterpret_cast<void*>(GetProcAddress(kernel, call.name));
        }
        void add(const void* image, std::size_t size, std::wstring_view name) {
            std::lock_guard guard(lock);
            // The plugin before this one is loaded.
            for (auto& plugin : all) plugin.detach(allocates);
            auto& plugin = all.emplace_back(reinterpret_cast<std::uintptr_t>(image), size, std::wstring(name));
            std::ranges::copy(originals, plugin.call);
            if (!plugin.attach(opens)) return all.pop_back();
            // None of its code has run yet, and no other mod has changed it. S.L.A.C.K. puts jumps into PapyrusUtil just before SKSE starts it.
            const auto module = reinterpret_cast<HMODULE>(plugin.base);
            plugin.key = watch ? ImageKey::of(module) : ImageKey::of(module, watched);
        }
        void remove(const void* image) noexcept {
            std::lock_guard guard(lock);
            all.remove_if([=](const Plugin& p) { return p.base == reinterpret_cast<std::uintptr_t>(image); });
        }
        // The plugin that this code belongs to reads the list now.
        void reads(const void* code) noexcept {
            std::lock_guard guard(lock);
            for (auto& plugin : all) {
                if (reinterpret_cast<std::uintptr_t>(code) - plugin.base >= plugin.size) continue;
                ++lists;
                if (std::exchange(plugin.reader, true)) return;
                if (!watch && !plugin.key.in(watched)) {
                    ++others;
                    return;
                }
                // Without its own C runtime a plugin imports none of these, and then others may free its blocks.
                if (plugin.attach(releases) && plugin.attach(reallocates) && plugin.attach(measures) && plugin.attach(allocates)) ++users;
                return;
            }
        }
        // The plugins that read the list, for the log.
        void readers(auto&& each) {
            std::lock_guard guard(lock);
            for (const auto& plugin : all) if (plugin.reader) each(plugin.name, plugin.key);
        }
        struct Stats { std::uint64_t plugins, users, others, lists; int kept; };
        // Once every plugin is loaded, only the plugins that still hold blocks need the functions that take them back.
        Stats end(bool held) noexcept {
            std::lock_guard guard(lock);
            Stats s{all.size(), users, others, lists, 0};
            for (auto& plugin : all) {
                s.kept += !plugin.detach(opens);
                s.kept += !plugin.detach(allocates);
                if (!held) for (const auto i : {releases, reallocates, measures}) s.kept += !plugin.detach(i);
            }
            return s;
        }
    };
    inline Plugins plugins;

    __declspec(noinline) inline HANDLE WINAPI open(LPCWSTR path, DWORD access, DWORD share, LPSECURITY_ATTRIBUTES security,
                                                   DWORD disposition, DWORD flags, HANDLE model) {
        // versiondb.h writes the path like this. Newer headers use other slashes and no map.
        constexpr std::wstring_view list = L"Data\\SKSE\\Plugins\\version";
        if (path && loading() && !_wcsnicmp(path, list.data(), list.size())) {
            const auto error = GetLastError();
            plugins.reads(_ReturnAddress());
            SetLastError(error);
        }
        return CreateFileW(path, access, share, security, disposition, flags, model);
    }

    // Windows calls this after it has filled in the imports of a DLL and before any code of the DLL runs.
    struct Image {
        ULONG flags;
        const UNICODE_STRING* path;
        const UNICODE_STRING* name;
        void* base;
        ULONG size;
    };
    inline void CALLBACK loaded(ULONG reason, const Image* image, void*) noexcept {
        if (reason == 2) return plugins.remove(image->base);
        if (reason != 1 || !loading()) return;
        const std::wstring_view path{image->path->Buffer, image->path->Length / sizeof(wchar_t)};
        constexpr std::wstring_view folder = L"\\SKSE\\Plugins\\";
        const auto name = path.rfind(L'\\') + 1;
        if (name < folder.size() || _wcsnicmp(path.data() + name - folder.size(), folder.data(), folder.size())) return;
        try { plugins.add(image->base, image->size, path.substr(name)); }
        catch (...) {}
    }

    inline bool install(bool audit) {
        using Register = NTSTATUS(NTAPI*)(ULONG, decltype(&loaded), void*, void**);
        const auto add = reinterpret_cast<Register>(GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "LdrRegisterDllNotification"));
        if (!add) return false;
        heap = GetProcessHeap();
        if (audit) watch = new Watch;
        plugins.begin();
        owner = GetCurrentThreadId();
        void* cookie{};
        if (add(0, &loaded, nullptr, &cookie) >= 0) return true;
        owner = 0;
        return false;
    }
    struct Stats : Plugins::Stats { std::uint64_t taken, held; };
    // All plugins are loaded. The notification stays. Without an owner it only forgets unloaded plugins.
    inline Stats restore() noexcept {
        owner = 0;
        const auto held = nodes.finish();
        return {plugins.end(held || watch), taken, held};
    }
}
