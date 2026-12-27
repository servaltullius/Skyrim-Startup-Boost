#pragma once
#include "Blocks.h"
#include "../suite/ScopedImport.h"
#include <atomic>
#include <cstring>
#include <iterator>
#include <mutex>
#include <unordered_map>

namespace startup::suite::PluginMemory {
    // Some plugins build large structures of small strings and nodes while the game loads its data.
    // The process heap puts such blocks at random places, and most of the time goes to cache misses.
    // These plugins bring their own C runtime, so all that they do with a block goes through four
    // functions of KERNEL32 that only they import. Until the main menu, the thread that loads the
    // data gets their small blocks from memory of our own.
    inline std::atomic<DWORD> owner;
    inline std::atomic_bool inside;
    inline HANDLE heap;
    inline Blocks blocks;
    inline std::uint64_t taken;

    // Whether this thread has the blocks to itself. end() waits for it.
    class Turn {
        bool mine;
    public:
        Turn() noexcept : mine(owner.load(std::memory_order_relaxed) == GetCurrentThreadId()) {
            if (!mine) return;
            inside.store(true, std::memory_order_relaxed);
            std::atomic_signal_fence(std::memory_order_seq_cst);  // FlushProcessWriteBuffers() is the other half.
            mine = owner.load(std::memory_order_relaxed) != 0;
            if (!mine) inside.store(false, std::memory_order_release);
        }
        ~Turn() { if (mine) inside.store(false, std::memory_order_release); }
        Turn(const Turn&) = delete;
        Turn& operator=(const Turn&) = delete;
        explicit operator bool() const noexcept { return mine; }
    };

    // An audit leaves the blocks in the process heap. It looks whether only the plugins free them,
    // and it overwrites what they free, so a plugin that still reads it does not get the same result.
    class Watch {
        std::mutex lock;
        std::unordered_map<void*, std::size_t> all;
        std::uint64_t seen{}, reused{};
    public:
        // Every block that a plugin gets. One that is still in the list was freed by somebody else.
        void add(void* block, std::size_t bytes, bool ours) {
            std::lock_guard guard(lock);
            reused += all.erase(block);
            if (!ours) return;
            all.emplace(block, bytes);
            ++seen;
        }
        void remove(void* block, bool freed) {
            std::lock_guard guard(lock);
            const auto i = all.find(block);
            if (i == all.end()) return;
            if (freed) std::memset(block, 0xdd, i->second);
            all.erase(i);
        }
        struct Result { std::uint64_t seen, held, different; };
        Result finish() {
            std::lock_guard guard(lock);
            Result result{seen, all.size(), reused};
            for (const auto& [block, bytes] : all)
                result.different += !HeapValidate(heap, 0, block) || HeapSize(heap, 0, block) != bytes;
            all.clear();
            return result;
        }
    };
    inline Watch* watch;  // Only in an audit.

    inline LPVOID WINAPI allocate(HANDLE from, DWORD flags, SIZE_T bytes) {
        bool ours{};
        if (bytes <= Blocks::largest && !flags && from == heap) {
            const Turn turn;
            ours = bool(turn);
            if (ours && !watch)
                if (const auto block = blocks.take(bytes)) {
                    ++taken;
                    return block;
                }
        }
        const auto block = HeapAlloc(from, flags, bytes);
        if (watch && block) watch->add(block, bytes, ours);
        return block;
    }
    inline BOOL WINAPI release(HANDLE from, DWORD flags, LPVOID block) {
        if (blocks.contains(block)) {
            if (const Turn turn; turn) blocks.give(block);
            else blocks.drop(block);
            return TRUE;
        }
        if (watch) watch->remove(block, true);
        return HeapFree(from, flags, block);
    }
    inline LPVOID WINAPI reallocate(HANDLE from, DWORD flags, LPVOID block, SIZE_T bytes) {
        if (!blocks.contains(block)) {
            if (watch) watch->remove(block, false);
            const auto other = HeapReAlloc(from, flags, block, bytes);
            if (watch && other) watch->add(other, bytes, false);
            return other;
        }
        const auto before = blocks.size(block);
        if (blocks.resize(block, bytes)) {
            if (flags & HEAP_ZERO_MEMORY && bytes > before) std::memset(static_cast<char*>(block) + before, 0, bytes - before);
            return block;
        }
        if (flags & HEAP_REALLOC_IN_PLACE_ONLY) return nullptr;
        const auto other = allocate(from, flags & HEAP_ZERO_MEMORY, bytes);
        if (other) {
            std::memcpy(other, block, bytes < before ? bytes : before);
            release(from, 0, block);
        }
        return other;
    }
    inline SIZE_T WINAPI measure(HANDLE from, DWORD flags, LPCVOID block) {
        return blocks.contains(block) ? blocks.size(block) : HeapSize(from, flags, block);
    }

    // The heap functions that one plugin imports.
    class Plugin {
        // It must be able to give blocks back before it gets the first one.
        ScopedImport calls[4]{
            {"HeapFree", reinterpret_cast<void*>(&release)},
            {"HeapReAlloc", reinterpret_cast<void*>(&reallocate)},
            {"HeapSize", reinterpret_cast<void*>(&measure)},
            {"HeapAlloc", reinterpret_cast<void*>(&allocate)}
        };
    public:
        bool attach(HMODULE image) noexcept {
            // Our blocks are in no heap, so these would not find them.
            for (const auto name : {"HeapValidate", "HeapWalk"})
                if (ScopedImport{name, nullptr}.locate(image, "KERNEL32.dll")) return false;
            for (auto& call : calls) if (!call.resolve(image, "KERNEL32.dll")) return false;
            for (auto& call : calls)
                if (!call.change(true)) {
                    detach(false);
                    return false;
                }
            return true;
        }
        // Says how many functions could not be restored.
        int detach(bool held) noexcept {
            int kept{};
            for (auto call = std::rbegin(calls); call != std::rend(calls); ++call)
                if (call->attached && (!held || call == std::rbegin(calls))) kept += !call->change(false);
            return kept;
        }
    };

    struct Stats { std::uint64_t taken, held; std::size_t committed; };
    // The calling thread loads the data from now on.
    inline bool begin(bool audit) {
        heap = GetProcessHeap();
        if (audit) watch = new Watch;
        else if (!blocks.reserve()) return false;
        owner = GetCurrentThreadId();
        return true;
    }
    inline Stats end() noexcept {
        if (owner.exchange(0) != GetCurrentThreadId()) {
            FlushProcessWriteBuffers();
            while (inside.load(std::memory_order_acquire)) SwitchToThread();
        }
        return {taken, blocks.finish(), blocks.committed()};
    }
}
