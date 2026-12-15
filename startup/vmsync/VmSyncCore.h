#pragma once
#include <Windows.h>
#include <intrin.h>

#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstring>
#include <mutex>
#include <new>
#include <span>
#include <unordered_map>

namespace StartupVMSync {
    using Byte = std::uint8_t;
    using Word = std::array<Byte, 8>;
    static_assert(sizeof(std::uintptr_t) == sizeof(LONG64));

    inline bool accessible(const void* address, std::size_t bytes) noexcept {
        MEMORY_BASIC_INFORMATION region{};
        if (VirtualQuery(address, &region, sizeof(region)) != sizeof(region) ||
            region.State != MEM_COMMIT || (region.Protect & (PAGE_GUARD | PAGE_NOACCESS))) return false;
        const auto offset = reinterpret_cast<std::uintptr_t>(address) -
                            reinterpret_cast<std::uintptr_t>(region.BaseAddress);
        return offset <= region.RegionSize && bytes <= region.RegionSize - offset;
    }

    // Compare the entire preflight image in both directions. In particular a
    // rollback must never overwrite a third party's intervening change.
    class PatchWord {
    protected:
        using Protect = decltype(&::VirtualProtect);
        using Flush = decltype(&::FlushInstructionCache);
        static constexpr auto kWidth = sizeof(LONG64);
        void* address;
        LONG64 original;
        LONG64 replacement;
        DWORD origProt{};
        bool modified{};
        bool restorePending{};

        PatchWord(std::uintptr_t site, LONG64 before, LONG64 after) noexcept :
            address(reinterpret_cast<void*>(site)), original(before), replacement(after) {}

        bool restore(Protect protect, DWORD targetProt) noexcept {
            DWORD ignored{};
            restorePending = !protect(address, kWidth, targetProt, &ignored);
            return !restorePending;
        }

        bool exchange(bool undo, DWORD writable, Protect protect, Flush flush) noexcept {
            if (undo && !modified) return !restorePending || restore(protect, origProt);
            if ((!undo && (modified || restorePending)) || !accessible(address, kWidth)) return false;
            DWORD previous{};
            if (!protect(address, kWidth, writable, &previous)) return false;
            if (!undo) origProt = previous;
            const auto expected = undo ? replacement : original;
            const auto desired = undo ? original : replacement;
            const auto old = _InterlockedCompareExchange64(static_cast<volatile LONG64*>(address), desired, expected);
            const bool exchanged = old == expected;
            if (exchanged) modified = !undo;
            // On rollback: preserve the current page protection unless our own install
            // left restorePending, so a shared-page intervening owner keeps its protection.
            const DWORD targetProt = (undo && !restorePending) ? previous : origProt;
            const bool restored = restore(protect, targetProt);
            // Flush written instructions even after a protection restore failure.
            const bool flushed = !flush || !exchanged || flush(GetCurrentProcess(), address, kWidth);
            return exchanged && restored && flushed;
        }
    };

    class TextPatchSite final : private PatchWord {
        bool valid;

    public:
        TextPatchSite(std::uintptr_t site, Word expected, std::span<const Byte> prefix) noexcept :
            PatchWord(site, std::bit_cast<LONG64>(expected), 0),
            valid(!prefix.empty() && prefix.size() < kWidth) {
            if (valid) {
                std::memcpy(expected.data(), prefix.data(), prefix.size());
                replacement = std::bit_cast<LONG64>(expected);
            }
        }

        [[nodiscard]] bool install(Protect protect = VirtualProtect, Flush flush = FlushInstructionCache) noexcept {
            return valid && exchange(false, PAGE_EXECUTE_READWRITE, protect, flush);
        }
        [[nodiscard]] bool rollback(Protect protect = VirtualProtect, Flush flush = FlushInstructionCache) noexcept {
            return exchange(true, PAGE_EXECUTE_READWRITE, protect, flush);
        }
    };

    class VtablePatchSite final : private PatchWord {
    public:
        VtablePatchSite(std::uintptr_t site, std::uintptr_t expected, std::uintptr_t target) noexcept :
            PatchWord(site, std::bit_cast<LONG64>(expected), std::bit_cast<LONG64>(target)) {}

        [[nodiscard]] bool install(Protect protect = VirtualProtect) noexcept {
            return exchange(false, PAGE_READWRITE, protect, nullptr);
        }
        [[nodiscard]] bool rollback(Protect protect = VirtualProtect) noexcept {
            return exchange(true, PAGE_READWRITE, protect, nullptr);
        }
    };

    struct InstallResult {
        std::uint32_t failedSite{};  // One-based, zero on success.
        std::uint32_t rollbackFailedMask{};
    };

    template <class Text, class Slot>
    [[nodiscard]] InstallResult installSites(Text (&code)[3], Slot (&slots)[4]) noexcept {
        constexpr auto n = std::size(code);
        for (std::size_t i = 0; i < n + std::size(slots); ++i) {
            if (i < n ? code[i].install() : slots[i - n].install()) continue;
            InstallResult result{static_cast<std::uint32_t>(i + 1)};
            // This site may already have exchanged its word before reporting failure.
            for (std::size_t j = i + 1; j > 0; --j) {
                const auto k = j - 1;
                if (!(k < n ? code[k].rollback() : slots[k - n].rollback())) {
                    result.rollbackFailedMask |= 1u << k;
                }
            }
            return result;
        }
        return {};
    }

    inline thread_local std::uint32_t tls_questDepth = 0;
    inline thread_local std::uint32_t tls_exclLockDepth = 0;

    struct Statistics {
        std::atomic<std::uint64_t> submitted{}, completedRun{}, completedDtor{}, addFailed{};
        std::atomic<std::uint64_t> syncQuest{}, syncFallback{}, nullTasks{};
        std::atomic<std::uint64_t> waits{}, timeouts{}, unexpectedQuestPending{};
    };

    inline std::uint64_t readHandle(const void* task) noexcept {
        std::uint64_t handle;
        std::memcpy(&handle, static_cast<const Byte*>(task) + 0x30, sizeof(handle));
        return handle;
    }

    inline bool isQuestRecordFile(const void* file) noexcept {
        if (!file) return false;
        std::uint32_t form{};
        std::memcpy(&form, static_cast<const Byte*>(file) + 0x284, sizeof(form));
        return form == 0x54535551u;  // 'QUST' FourCC populated by TESFile::GetFormType.
    }

    struct LiveEntry {
        std::uint64_t handle{};
        std::uint64_t generation{};
    };

    struct VmSyncCoordinator {
        // An idle writer can outlive the first new submission or reactivation.
        // Take admission before L1. Only an outer writer skipping L1 needs
        // exclusive admission. All other outer accesses share it.
        SRWLOCK admission = SRWLOCK_INIT;
        SRWLOCK questAliasLock = SRWLOCK_INIT;  // L1

        // L2 is a leaf. Never acquire admission/L1, call the engine or log here.
        std::mutex pendingMutex;
        std::condition_variable pendingCv;
        std::unordered_map<void*, LiveEntry> liveTasks;
        std::unordered_map<std::uint64_t, std::uint32_t> pendingByHandle;
        std::uint64_t nextGeneration{};
        std::atomic<bool> armed{false};
        std::atomic<bool> active{false};
        std::atomic<std::uint64_t> pendingTasks{0};
        Statistics stats;
#ifdef STARTUP_VMSYNC_TEST
        unsigned failInsertion{};
#endif

        void reserve(std::size_t count) {
            liveTasks.reserve(count);
            pendingByHandle.reserve(count);
        }

        [[nodiscard]] bool shouldLockWrite() const noexcept {
            return active.load(std::memory_order_acquire) || pendingTasks.load(std::memory_order_acquire) > 0;
        }

        [[nodiscard]] bool onTaskSubmit(void* task, std::uint64_t handle, std::uint64_t* outGeneration = nullptr) {
            std::lock_guard lock(pendingMutex);
            const auto generation = ++nextGeneration;
            try {
#ifdef STARTUP_VMSYNC_TEST
                if (failInsertion == 1) throw std::bad_alloc{};
#endif
                const auto [it, inserted] = liveTasks.try_emplace(task, LiveEntry{handle, generation});
                if (!inserted) return false;
                try {
#ifdef STARTUP_VMSYNC_TEST
                    if (failInsertion == 2) throw std::bad_alloc{};
#endif
                    auto& count = pendingByHandle[handle];
                    if (count == UINT32_MAX) {
                        liveTasks.erase(it);
                        return false;
                    }
                    ++count;
                } catch (...) {
                    liveTasks.erase(it);
                    throw;
                }
            } catch (const std::bad_alloc&) {
                return false;
            }
            if (outGeneration) *outGeneration = generation;
            pendingTasks.fetch_add(1, std::memory_order_release);
            stats.submitted.fetch_add(1, std::memory_order_relaxed);
            return true;
        }

        bool onTaskComplete(void* task, std::uint64_t expectedGeneration = 0) noexcept {
            bool notify = false;
            {
                std::lock_guard lock(pendingMutex);
                const auto it = liveTasks.find(task);
                if (it == liveTasks.end()) return false;
                if (expectedGeneration && it->second.generation != expectedGeneration) return false;
                const auto handle = it->second.handle;
                liveTasks.erase(it);
                const auto pending = pendingByHandle.find(handle);
                if (--pending->second == 0) {
                    pendingByHandle.erase(pending);
                    notify = true;
                }
                pendingTasks.fetch_sub(1, std::memory_order_release);
            }
            if (notify) pendingCv.notify_all();
            return true;
        }

        template <class WarnCallback>
        void waitForHandle(std::uint64_t handle, WarnCallback&& warnFn, std::chrono::milliseconds warnInterval) {
            if (!pendingTasks.load(std::memory_order_acquire)) return;
            std::unique_lock lock(pendingMutex);
            const auto done = [&] { return pendingByHandle.find(handle) == pendingByHandle.end(); };
            if (done()) return;
            stats.waits.fetch_add(1, std::memory_order_relaxed);
            unsigned timeouts = 0;
            while (!pendingCv.wait_for(lock, warnInterval, done)) {
                // An already expired wait can return without dropping L2.
                // Give completers access even after the last warning.
                lock.unlock();
                stats.timeouts.fetch_add(1, std::memory_order_relaxed);
                if (timeouts < 128 && std::has_single_bit(++timeouts)) {
                    try {
                        warnFn(handle, timeouts);
                    } catch (...) { /* Diagnostics cannot interrupt the wait. */ }
                }
                lock.lock();
            }
        }

        bool checkUnexpectedQuestPending(std::uint64_t handle) {
            if (!pendingTasks.load(std::memory_order_acquire)) return false;
            std::lock_guard lock(pendingMutex);
            if (pendingByHandle.find(handle) == pendingByHandle.end()) return false;
            stats.unexpectedQuestPending.fetch_add(1, std::memory_order_relaxed);
            return true;
        }

        template <class WarnCallback>
        void beforeClearBoundInfo(std::uint64_t handle, WarnCallback&& warnFn,
                                  std::chrono::milliseconds warnInterval = std::chrono::seconds(5)) {
            if (!armed.load(std::memory_order_acquire)) return;
            if (tls_questDepth) checkUnexpectedQuestPending(handle);
            else waitForHandle(handle, warnFn, warnInterval);
        }

        template <class Add, class Run, class Finish, class Dtor>
        bool executeAddTask(void* ioMgr, void* task, Add&& origAddTask, Run&& origRun,
                            Finish&& origFinish, Dtor&& origDtor);

        template <class Run>
        void executeTaskRun(void* task, Run&& origRun);

        template <class Dtor>
        void* executeTaskDtor(void* task, std::uint32_t flags, Dtor&& origDtor) {
            // The allocator may reuse this very address inside origDtor.
            // liveTasks is guaranteed empty whenever pendingTasks == 0.
            if (armed.load(std::memory_order_acquire) &&
                pendingTasks.load(std::memory_order_acquire) > 0 &&
                onTaskComplete(task)) {
                stats.completedDtor.fetch_add(1, std::memory_order_relaxed);
            }
            return origDtor(task, flags);
        }
    };

    class QuestWriteGuard {
        VmSyncCoordinator& coord;
        bool idleWriter{};
        bool acquiredLock{};

    public:
        explicit QuestWriteGuard(VmSyncCoordinator& c) noexcept : coord(c) {
            ++tls_questDepth;
            if (tls_exclLockDepth) {
                ++tls_exclLockDepth;
                return;
            }
            const bool needLock = c.shouldLockWrite();
            if (tls_questDepth == 1) {
                idleWriter = !needLock;
                if (idleWriter) AcquireSRWLockExclusive(&c.admission);
                else AcquireSRWLockShared(&c.admission);
            }
            if (needLock || (idleWriter && c.shouldLockWrite())) {
                AcquireSRWLockExclusive(&c.questAliasLock);
                tls_exclLockDepth = 1;
                acquiredLock = true;
            }
        }
        QuestWriteGuard(const QuestWriteGuard&) = delete;
        QuestWriteGuard& operator=(const QuestWriteGuard&) = delete;
        ~QuestWriteGuard() noexcept {
            if (tls_exclLockDepth) --tls_exclLockDepth;
            if (acquiredLock) ReleaseSRWLockExclusive(&coord.questAliasLock);
            if (--tls_questDepth == 0) {
                if (idleWriter) ReleaseSRWLockExclusive(&coord.admission);
                else ReleaseSRWLockShared(&coord.admission);
            }
        }
    };

    class SharedReadGuard {
        VmSyncCoordinator& coord;
        // Any enclosing QuestWriteGuard already holds exclusive mutual exclusion
        // via admission(E) or admission(S)+L1(E), so nested reads need no lock.
        const bool entered{tls_questDepth == 0};

    public:
        explicit SharedReadGuard(VmSyncCoordinator& c) noexcept : coord(c) {
            if (!entered) return;
            AcquireSRWLockShared(&c.admission);
            AcquireSRWLockShared(&c.questAliasLock);
        }
        SharedReadGuard(const SharedReadGuard&) = delete;
        SharedReadGuard& operator=(const SharedReadGuard&) = delete;
        ~SharedReadGuard() noexcept {
            if (!entered) return;
            ReleaseSRWLockShared(&coord.questAliasLock);
            ReleaseSRWLockShared(&coord.admission);
        }
    };

    template <class Finish, class Dtor>
    class TaskCleanupGuard {
        void* task;
        Finish& finish;
        Dtor& dtor;

    public:
        TaskCleanupGuard(void* t, Finish& f, Dtor& d) noexcept : task(t), finish(f), dtor(d) {}
        TaskCleanupGuard(const TaskCleanupGuard&) = delete;
        TaskCleanupGuard& operator=(const TaskCleanupGuard&) = delete;
        ~TaskCleanupGuard() noexcept {
            // Finish owns the VMAD buffer. The deleting destructor independently
            // balances the engine's task count, even while Run is unwinding.
            try { finish(task); } catch (...) {}
            try { dtor(task, 1u); } catch (...) {}
        }
    };

    class TaskCompleteGuard {
        VmSyncCoordinator& coord;
        void* task;

    public:
        TaskCompleteGuard(VmSyncCoordinator& c, void* t) noexcept : coord(c), task(t) {}
        TaskCompleteGuard(const TaskCompleteGuard&) = delete;
        TaskCompleteGuard& operator=(const TaskCompleteGuard&) = delete;
        ~TaskCompleteGuard() noexcept {
            if (coord.onTaskComplete(task)) coord.stats.completedRun.fetch_add(1, std::memory_order_relaxed);
        }
    };

    template <class Add, class Run, class Finish, class Dtor>
    bool VmSyncCoordinator::executeAddTask(void* ioMgr, void* task, Add&& origAddTask, Run&& origRun,
                                         Finish&& origFinish, Dtor&& origDtor) {
        if (!task) {
            stats.nullTasks.fetch_add(1, std::memory_order_relaxed);
            return false;
        }
        if (!armed.load(std::memory_order_acquire)) return origAddTask(ioMgr, task);
        if (tls_questDepth) {
            stats.syncQuest.fetch_add(1, std::memory_order_relaxed);
            TaskCleanupGuard cleanup(task, origFinish, origDtor);
            origRun(task);
            return true;
        }
        const auto handle = readHandle(task);
        std::uint64_t generation{};
        if (!onTaskSubmit(task, handle, &generation)) {
            // TESDataHandler::ConstructObjectList runs single-threaded on TESInitThread,
            // so this synchronous fallback finishes before any subsequent ClearBoundInfo
            // for the same handle can execute on TESInitThread.
            stats.syncFallback.fetch_add(1, std::memory_order_relaxed);
            SharedReadGuard read(*this);
            TaskCleanupGuard cleanup(task, origFinish, origDtor);
            origRun(task);
            return true;
        }

        // Only undo our exact submission generation on a failed handoff so an
        // intervening hook that already ran, freed, and reused this address cannot
        // have its newer registration erased.
        try {
            if (origAddTask(ioMgr, task)) return true;
        } catch (...) {
            onTaskComplete(task, generation);
            stats.addFailed.fetch_add(1, std::memory_order_relaxed);
            throw;
        }
        onTaskComplete(task, generation);
        stats.addFailed.fetch_add(1, std::memory_order_relaxed);
        return false;
    }

    template <class Run>
    void VmSyncCoordinator::executeTaskRun(void* task, Run&& origRun) {
        if (!armed.load(std::memory_order_acquire)) return origRun(task);
        TaskCompleteGuard complete(*this, task);
        SharedReadGuard read(*this);  // Unwind L1 before taking L2 in complete.
        origRun(task);
    }
}
