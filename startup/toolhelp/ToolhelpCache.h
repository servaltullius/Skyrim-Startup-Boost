#pragma once

#include <Windows.h>
#include <TlHelp32.h>
#include <winternl.h>

#include <array>
#include <atomic>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <utility>

namespace ToolhelpFast {
    static_assert(sizeof(void*) == 8 && sizeof(THREADENTRY32) == 28);
    constexpr size_t kHeaderMin = 0x40;

    inline bool validateSectionHeader(size_t viewSize, uint32_t threadCount, uint64_t threadOff) noexcept {
        if (viewSize < kHeaderMin || threadOff < kHeaderMin || threadOff > viewSize) return false;
        return threadCount <= (viewSize - threadOff) / sizeof(THREADENTRY32);
    }

    template <class Fn>
    bool resolveProc(HMODULE module, const char* name, Fn& fn) noexcept {
        fn = std::bit_cast<Fn>(GetProcAddress(module, name));
        return fn != nullptr;
    }

    struct NtApi {
        NTSTATUS (NTAPI* mapViewOfSection)(HANDLE, HANDLE, PVOID*, ULONG_PTR, SIZE_T, PLARGE_INTEGER,
                                           PSIZE_T, ULONG, ULONG, ULONG){};
        NTSTATUS (NTAPI* unmapViewOfSection)(HANDLE, PVOID){};
        NTSTATUS (NTAPI* compareObjects)(HANDLE, HANDLE){};
        NTSTATUS (NTAPI* duplicateObject)(HANDLE, HANDLE, HANDLE, PHANDLE, ACCESS_MASK, ULONG, ULONG){};
        decltype(&NtQueryObject) queryObject{};
        decltype(&NtClose) close{};

        bool resolve() noexcept {
            const auto mod = GetModuleHandleW(L"ntdll.dll");
            return mod && resolveProc(mod, "NtMapViewOfSection", mapViewOfSection) &&
                   resolveProc(mod, "NtUnmapViewOfSection", unmapViewOfSection) &&
                   resolveProc(mod, "NtCompareObjects", compareObjects) &&
                   resolveProc(mod, "NtDuplicateObject", duplicateObject) &&
                   resolveProc(mod, "NtQueryObject", queryObject) && resolveProc(mod, "NtClose", close);
        }
    };

    struct ToolhelpApi {
        decltype(&CreateToolhelp32Snapshot) create{};
        decltype(&Thread32First) first{};
        decltype(&Thread32Next) next{};
        decltype(&CloseHandle) close{};

        bool resolve() noexcept {
            const auto kernel = GetModuleHandleW(L"kernel32.dll");
            const auto base = GetModuleHandleW(L"KernelBase.dll");
            return kernel && base && resolveProc(kernel, "CreateToolhelp32Snapshot", create) &&
                   resolveProc(kernel, "Thread32First", first) && resolveProc(kernel, "Thread32Next", next) &&
                   resolveProc(base, "CloseHandle", close);
        }
    };

    inline bool validHandle(HANDLE h) noexcept {
        return h && h != INVALID_HANDLE_VALUE;
    }

    struct ScopedWinHandle {
        HANDLE value;
        decltype(&CloseHandle) closer;

        explicit ScopedWinHandle(HANDLE h, decltype(&CloseHandle) fn = &CloseHandle) : value(h), closer(fn) {}
        ScopedWinHandle(const ScopedWinHandle&) = delete;
        ScopedWinHandle& operator=(const ScopedWinHandle&) = delete;
        ~ScopedWinHandle() { if (validHandle(value)) closer(value); }

        bool close() noexcept {
            if (!closer(value)) return false;
            value = nullptr;
            return true;
        }
    };

    struct ScopedNtHandle {
        const NtApi& nt;
        HANDLE value{};

        explicit ScopedNtHandle(const NtApi& api) : nt(api) {}
        ScopedNtHandle(const ScopedNtHandle&) = delete;
        ScopedNtHandle& operator=(const ScopedNtHandle&) = delete;
        ~ScopedNtHandle() { if (value) nt.close(value); }

        bool duplicateRef(HANDLE h) noexcept {
            const auto process = GetCurrentProcess();
            return nt.duplicateObject(process, h, process, &value, 0, 0, 0) == 0 && value;
        }
    };

    // The reference keeps the object alive. Only the caller's handle determines
    // whether this call may use the writable view. Pin both checks to one duplicate.
    inline bool verifyHandleAccess(const NtApi& nt, HANDLE h, HANDLE refHandle) noexcept {
        const auto process = GetCurrentProcess();
        HANDLE tmp{};
        if (nt.duplicateObject(process, h, process, &tmp, 0, 0, DUPLICATE_SAME_ACCESS) != 0 || !tmp) {
            return false;
        }
        PUBLIC_OBJECT_BASIC_INFORMATION obi{};
        const bool ok = nt.compareObjects(tmp, refHandle) == 0 &&
                        nt.queryObject(tmp, ObjectBasicInformation, &obi, sizeof(obi), nullptr) == 0 &&
                        (obi.GrantedAccess & SECTION_MAP_WRITE) != 0;
        nt.close(tmp);
        return ok;
    }

    // Freeze the validated bounds at insertion. The cursor stays in the real
    // section so native enumeration through any duplicate sees the same position.
    struct ThreadView {
        std::byte* base{};
        uint64_t offset{};
        uint32_t count{};

        volatile LONG* cursor() const noexcept {
            return reinterpret_cast<volatile LONG*>(base + 0x3C);
        }

        uint32_t position() const noexcept {
            return static_cast<uint32_t>(InterlockedCompareExchange(cursor(), 0, 0));
        }

        const std::byte* record(uint32_t i) const noexcept {
            return base + offset + sizeof(THREADENTRY32) * i;
        }
    };

    struct ScopedSectionView {
        const NtApi& nt;
        ThreadView view{};

        explicit ScopedSectionView(const NtApi& api) : nt(api) {}
        ScopedSectionView(const ScopedSectionView&) = delete;
        ScopedSectionView& operator=(const ScopedSectionView&) = delete;
        ~ScopedSectionView() { if (view.base) nt.unmapViewOfSection(GetCurrentProcess(), view.base); }

        bool map(HANDLE h) noexcept {
            LARGE_INTEGER off{};
            SIZE_T size{};
            void* base{};
            constexpr ULONG viewShare = 1;
            if (nt.mapViewOfSection(h, GetCurrentProcess(), &base, 0, 0, &off, &size, viewShare,
                                    0, PAGE_READWRITE) != 0 || !base) return false;
            view.base = static_cast<std::byte*>(base);
            if (size < kHeaderMin) return false;
            std::memcpy(&view.count, view.base + 0x0C, sizeof(view.count));
            std::memcpy(&view.offset, view.base + 0x28, sizeof(view.offset));
            return validateSectionHeader(size, view.count, view.offset);
        }
    };

    inline bool probeToolhelpSectionLayout(NtApi& nt, ToolhelpApi& api) noexcept {
        if (!nt.resolve() || !api.resolve()) return false;
        const HANDLE h = api.create(TH32CS_SNAPTHREAD, 0);
        ScopedWinHandle snapshot(h, api.close);
        ScopedSectionView mapping(nt);
        if (!validHandle(h) || !mapping.map(h)) return false;
        const auto& view = mapping.view;
        if (!view.count || view.position() != 0) return false;
        auto matches = [&](auto fn, uint32_t i) {
            THREADENTRY32 te{sizeof(THREADENTRY32)};
            return fn(h, &te) == TRUE && view.position() == i + 1 &&
                   std::memcmp(&te, view.record(i), sizeof(te)) == 0;
        };
        if (!matches(api.first, 0) || (view.count >= 2 && !matches(api.next, 1))) return false;
        InterlockedExchange(view.cursor(), static_cast<LONG>(view.count - 1));
        if (!matches(api.next, view.count - 1)) return false;
        THREADENTRY32 end{sizeof(THREADENTRY32)};
        if (api.next(h, &end) != FALSE || GetLastError() != ERROR_NO_MORE_FILES) return false;

        ScopedNtHandle ref(nt);
        return ref.duplicateRef(h) && verifyHandleAccess(nt, h, ref.value) &&
               snapshot.close() && !verifyHandleAccess(nt, h, ref.value);
    }

    struct Statistics {
        std::atomic<uint64_t> snapsTotal{}, snapsCached{}, firstHits{}, nextHits{};
        std::atomic<uint64_t> staleEvicts{}, accessRejects{}, fullMisses{}, closeDetaches{}, reclaims{};
    };

    struct SnapshotCache {
        static_assert(std::atomic<uint64_t>::is_always_lock_free && std::atomic<HANDLE>::is_always_lock_free);
        static constexpr uint64_t kLiveBit = 1ull << 30;
        static constexpr uint64_t kBusyBit = 1ull << 31;
        static constexpr uint64_t kRefs = kLiveBit - 1;
        static constexpr uint64_t kGeneration = 1ull << 32;
        static constexpr uint64_t kLowBits = kGeneration - 1;

        struct Slot {
            // High 32 bits are the generation. LIVE owns one reference.
            // BUSY exclusively owns the fields during insertion and final cleanup.
            std::atomic<uint64_t> state{};
            std::atomic<HANDLE> handle{};
            HANDLE refHandle{};
            ThreadView view{};
        };

        NtApi nt{};
        Statistics stats{};
        std::atomic<uint32_t> liveCount{};
        std::array<Slot, 64> slots{};

        static uint32_t genOf(uint64_t state) noexcept {
            return static_cast<uint32_t>(state >> 32);
        }

        void releaseSlot(Slot& slot) noexcept {
            auto st = slot.state.load(std::memory_order_acquire);
            for (;;) {
                if ((st & kLiveBit) || (st & kRefs) > 1) {
                    if (slot.state.compare_exchange_weak(st, st - 1, std::memory_order_acq_rel)) return;
                } else {
                    const auto empty = st & ~kLowBits;
                    if (!slot.state.compare_exchange_weak(st, empty | kBusyBit, std::memory_order_acq_rel)) continue;
                    nt.unmapViewOfSection(GetCurrentProcess(), slot.view.base);
                    nt.close(slot.refHandle);
                    slot.handle.store(nullptr, std::memory_order_release);
                    slot.state.store(empty, std::memory_order_release);
                    return;
                }
            }
        }

        bool tryAcquire(Slot& slot, HANDLE h) noexcept {
            auto st = slot.state.load(std::memory_order_acquire);
            while ((st & kLiveBit) && (st & kRefs) != kRefs) {
                if (!slot.state.compare_exchange_weak(st, st + 1, std::memory_order_acq_rel)) continue;
                if (slot.handle.load(std::memory_order_acquire) == h) return true;
                releaseSlot(slot);
                break;
            }
            return false;
        }

        Slot* tryAcquireByHandle(HANDLE h) noexcept {
            for (auto& slot : slots) {
                if (slot.handle.load(std::memory_order_acquire) == h && tryAcquire(slot, h)) return &slot;
            }
            return nullptr;
        }

        // Caller holds a temporary reference until after the owner's is dropped.
        bool detachLive(Slot& slot, uint32_t expectedGen) noexcept {
            auto st = slot.state.load(std::memory_order_acquire);
            while ((st & kLiveBit) && genOf(st) == expectedGen) {
                if (slot.state.compare_exchange_weak(st, (st & ~kLiveBit) - 1, std::memory_order_acq_rel)) {
                    liveCount.fetch_sub(1, std::memory_order_acq_rel);
                    return true;
                }
            }
            return false;
        }

        uint32_t detachByHandle(HANDLE h) noexcept {
            uint32_t detached = 0;
            for (auto& slot : slots) {
                if (slot.handle.load(std::memory_order_acquire) != h || !tryAcquire(slot, h)) continue;
                if (detachLive(slot, genOf(slot.state.load(std::memory_order_acquire)))) ++detached;
                releaseSlot(slot);
            }
            return detached;
        }

        void reclaimStaleSlots() noexcept {
            for (auto& slot : slots) {
                const auto h = slot.handle.load(std::memory_order_acquire);
                if (!h || !tryAcquire(slot, h)) continue;
                const auto gen = genOf(slot.state.load(std::memory_order_acquire));
                if (!verifyHandleAccess(nt, h, slot.refHandle) && detachLive(slot, gen)) {
                    stats.reclaims.fetch_add(1, std::memory_order_relaxed);
                }
                releaseSlot(slot);
            }
        }

        bool claim(HANDLE h, ScopedNtHandle& ref, ScopedSectionView& mapping) noexcept {
            for (auto& slot : slots) {
                auto st = slot.state.load(std::memory_order_acquire);
                if (st & kLowBits) continue;
                const auto gen = st + kGeneration;
                if (!slot.state.compare_exchange_strong(st, gen | kBusyBit, std::memory_order_acq_rel)) continue;
                slot.refHandle = std::exchange(ref.value, nullptr);
                slot.view = std::exchange(mapping.view, ThreadView{});
                slot.handle.store(h, std::memory_order_release);
                liveCount.fetch_add(1, std::memory_order_acq_rel);
                slot.state.store(gen | kLiveBit | 1, std::memory_order_release);
                return true;
            }
            return false;
        }

        // Both guards have been destroyed when the hook restores LastError.
        bool insert(HANDLE h) noexcept {
            const auto stale = detachByHandle(h);
            if (stale) stats.staleEvicts.fetch_add(stale, std::memory_order_relaxed);
            ScopedNtHandle ref(nt);
            ScopedSectionView mapping(nt);
            if (!ref.duplicateRef(h) || !mapping.map(h)) return false;
            if (!claim(h, ref, mapping)) {
                reclaimStaleSlots();
                if (!claim(h, ref, mapping)) {
                    stats.fullMisses.fetch_add(1, std::memory_order_relaxed);
                    return false;
                }
            }
            stats.snapsCached.fetch_add(1, std::memory_order_relaxed);
            return true;
        }
    };

    // Match the order of writes even on a faulting output buffer. First
    // publishes its reset after the copy. Next consumes its index before it.
    inline int enumViewFirst(const ThreadView& view, LPTHREADENTRY32 out) {
        if (!view.count) {
            std::memset(reinterpret_cast<std::byte*>(out) + sizeof(DWORD), 0, sizeof(*out) - sizeof(DWORD));
            return 0;
        }
        std::memcpy(out, view.record(0), sizeof(*out));
        InterlockedExchange(view.cursor(), 1);
        return 1;
    }

    inline int enumViewNext(const ThreadView& view, LPTHREADENTRY32 out) {
        auto cur = view.position();
        while (cur < view.count) {
            const auto prior = static_cast<uint32_t>(InterlockedCompareExchange(
                view.cursor(), static_cast<LONG>(cur + 1), static_cast<LONG>(cur)));
            if (prior == cur) {
                std::memcpy(out, view.record(cur), sizeof(*out));
                return 1;
            }
            cur = prior;
        }
        return 0;
    }

    // No C++ unwind objects here: /EHsc must also release the pin during
    // structured exception unwinding, without handling the caller's exception.
    __declspec(noinline) inline int enumWithSeh(SnapshotCache& cache, SnapshotCache::Slot& slot,
                                               HANDLE h, LPTHREADENTRY32 out, bool first) {
        int outcome = -1;
        __try {
            const auto gen = SnapshotCache::genOf(slot.state.load(std::memory_order_acquire));
            if (!verifyHandleAccess(cache.nt, h, slot.refHandle)) {
                cache.stats.accessRejects.fetch_add(1, std::memory_order_relaxed);
                if (cache.detachLive(slot, gen)) cache.stats.staleEvicts.fetch_add(1, std::memory_order_relaxed);
            } else if (first) {
                cache.stats.firstHits.fetch_add(1, std::memory_order_relaxed);
                outcome = enumViewFirst(slot.view, out);
            } else {
                cache.stats.nextHits.fetch_add(1, std::memory_order_relaxed);
                outcome = enumViewNext(slot.view, out);
            }
        } __finally {
            cache.releaseSlot(slot);
        }
        return outcome;
    }
}
