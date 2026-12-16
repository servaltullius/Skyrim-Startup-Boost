#define STARTUP_VMSYNC_TEST
#include "../startup/vmsync/VmSyncCore.h"

#include <barrier>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <thread>
#include <vector>

namespace {
    using namespace StartupVMSync;
    using namespace std::chrono_literals;

    [[noreturn]] void fail(int line, const char* condition) {
        std::fprintf(stderr, "FAIL line %d: %s (LastError=%lu)\n", line, condition, GetLastError());
        std::exit(1);
    }
#define CHECK(expr) do { if (!(expr)) fail(__LINE__, #expr); } while (false)

    struct Task {
        Byte data[0x30]{};
        std::uint64_t handle;
        explicit Task(std::uint64_t h) : handle(h) {}
    };
    static_assert(offsetof(Task, handle) == 0x30 && sizeof(Task) == 0x38);

    std::atomic<unsigned> unexpectedCalls{};
    constexpr auto unexpected = [](auto...) {
        ++unexpectedCalls;
        return false;
    };

    void arm(VmSyncCoordinator& c) {
        c.reserve(4096);
        c.active.store(true, std::memory_order_release);
        c.armed.store(true, std::memory_order_release);
    }

    void submit(VmSyncCoordinator& c, Task& task) {
        CHECK(c.executeAddTask(&c, &task, [&](void* manager, void* p) {
            CHECK(manager == &c && p == &task);
            CHECK(c.pendingTasks.load() > 0);
            return true;
        }, unexpected, unexpected, unexpected));
    }

    void checkEmpty(VmSyncCoordinator& c) {
        std::lock_guard lock(c.pendingMutex);
        CHECK(c.pendingTasks == 0 && c.liveTasks.empty() && c.pendingByHandle.empty());
    }

    template <class Pred>
    void await(Pred done) {
        const auto until = std::chrono::steady_clock::now() + 5s;
        while (!done()) {
            CHECK(std::chrono::steady_clock::now() < until);
            std::this_thread::yield();
        }
    }

    void testAliasStress() {
        VmSyncCoordinator c;
        arm(c);
        constexpr int workers = 8, rounds = 2048;
        struct Alias { std::uint64_t epoch, inverse; };
        std::uint64_t epoch = 1;
        std::vector<Alias> aliases{{epoch, ~epoch}};
        std::atomic<bool> writing{};
        std::atomic<unsigned> readers{}, torn{}, freed{};
        auto inspect = [&] {
            if (aliases.empty()) ++freed;
            for (const auto& alias : aliases) {
                if (!alias.epoch) ++freed;
                else if (alias.epoch != epoch || alias.inverse != ~epoch) ++torn;
            }
        };
        std::barrier phase(workers + 1);
        std::barrier shared(workers);
        std::array<std::thread, workers> threads;
        for (int i = 0; i < workers; ++i) {
            threads[i] = std::thread([&, i] {
                Task task(0x100000000ull + i);
                for (int r = 0; r < rounds; ++r) {
                    submit(c, task);
                    phase.arrive_and_wait();
                    c.executeTaskRun(&task, [&](void* p) {
                        CHECK(p == &task && tls_questDepth == 0);
                        ++readers;
                        CHECK(!writing);
                        if (!r) shared.arrive_and_wait(); // Prove all eight can read together.
                        inspect();
                        if ((r + i) % 16 == 0) std::this_thread::yield();
                        inspect();
                        --readers;
                    });
                    CHECK(c.executeTaskDtor(&task, 0, [](void* p, std::uint32_t) { return p; }) == &task);
                    phase.arrive_and_wait();
                }
            });
        }
        for (int r = 0; r < rounds; ++r) {
            phase.arrive_and_wait();
            if (r) {
                QuestWriteGuard construct(c);
                writing = true;
                CHECK(readers == 0);
                c.beforeClearBoundInfo(77, unexpected);
                {
                    QuestWriteGuard clear(c);
                    for (auto& alias : aliases) alias.epoch = 0;
                    std::vector<Alias>().swap(aliases);
                }
                ++epoch; // InitializeData, while aliases is empty.
                std::this_thread::yield();
                {
                    QuestWriteGuard load(c);
                    aliases.resize(1 + r % 31, Alias{epoch, ~epoch});
                    Task quest(77);
                    unsigned stage = 0;
                    CHECK(c.executeAddTask(nullptr, &quest, unexpected, [&](void* p) {
                        CHECK(p == &quest && tls_exclLockDepth == 2 && stage++ == 0);
                        inspect();
                    }, [&](void* p) {
                        CHECK(p == &quest && stage++ == 1);
                    }, [&](void* p, std::uint32_t flags) {
                        CHECK(p == &quest && flags == 1 && stage++ == 2);
                        return p;
                    }));
                    CHECK(stage == 3);
                }
                CHECK(readers == 0);
                writing = false;
            }
            phase.arrive_and_wait();
        }
        for (auto& t : threads) t.join();
        CHECK(!torn && !freed);
        CHECK(c.stats.syncQuest == rounds - 1 && c.stats.submitted == rounds * workers);
        CHECK(c.stats.completedRun == c.stats.submitted && !c.stats.completedDtor);
        checkEmpty(c);
        std::printf("  workers=%d runs=%llu syncQuest=%llu torn=%u freed=%u\n", workers,
                    c.stats.completedRun.load(), c.stats.syncQuest.load(), torn.load(), freed.load());
    }

    void testActiveTransitions() {
        VmSyncCoordinator c;
        arm(c);
        constexpr int rounds = 512;
        std::barrier phase(2);
        std::atomic<bool> writing{};
        std::atomic<unsigned> overlaps{};
        std::thread producer([&] {
            Task task(11);
            for (int r = 0; r < rounds; ++r) {
                phase.arrive_and_wait(); // Writer already chose whether to take L1.
                c.active.store(!(r & 1), std::memory_order_release);
                submit(c, task);
                // Probe from the other thread before letting the writer leave.
                auto* held = (r & 1) ? &c.questAliasLock : &c.admission;
                CHECK(!TryAcquireSRWLockShared(held));
                // Active writer must also hold admission(SHARED) so an idle writer cannot overlap.
                if (r & 1) CHECK(!TryAcquireSRWLockExclusive(&c.admission));
                phase.arrive_and_wait();
                c.executeTaskRun(&task, [&](void*) {
                    if (writing) ++overlaps;
                });
                phase.arrive_and_wait();
            }
        });
        for (int r = 0; r < rounds; ++r) {
            c.active.store((r & 1) != 0, std::memory_order_release);
            {
                QuestWriteGuard outer(c);
                CHECK(tls_questDepth == 1 && tls_exclLockDepth == unsigned(r & 1));
                writing = true;
                phase.arrive_and_wait();
                phase.arrive_and_wait();
                {
                    QuestWriteGuard nested(c);
                    CHECK(tls_questDepth == 2 && tls_exclLockDepth == 1u + (r & 1));
                }
                std::this_thread::yield();
                writing = false;
            }
            phase.arrive_and_wait();
            CHECK(!tls_questDepth && !tls_exclLockDepth && !c.pendingTasks);
        }
        producer.join();
        CHECK(!overlaps && c.stats.completedRun == rounds);
        checkEmpty(c);
        std::printf("  transitions=%d unprotected=%u\n", rounds, overlaps.load());
    }

    void testHandleWait() {
        VmSyncCoordinator c;
        arm(c);
        constexpr std::uint64_t handle = 0x800000010000002aull;
        Task a(handle), b(handle), unrelated(42);
        submit(c, a);
        submit(c, b);
        submit(c, unrelated);
        for (unsigned h = 100; h < 200; ++h) c.beforeClearBoundInfo(h, unexpected);
        CHECK(c.pendingByHandle.size() == 2 && c.pendingByHandle.at(handle) == 2);

        std::atomic<bool> cleared{};
        std::thread waiter([&] {
            c.beforeClearBoundInfo(handle, unexpected);
            cleared = true;
        });
        await([&] { return c.stats.waits.load() == 1; });
        c.executeTaskRun(&a, [](void*) {});
        {
            std::lock_guard lock(c.pendingMutex);
            CHECK(c.pendingByHandle.at(handle) == 1 && !cleared);
        }
        c.executeTaskRun(&b, [](void*) {});
        await([&] { return cleared.load(); });
        waiter.join();
        CHECK(c.pendingTasks == 1 && c.pendingByHandle.size() == 1);
        CHECK(c.pendingByHandle.at(unrelated.handle) == 1);
        CHECK(c.onTaskComplete(&unrelated));
        checkEmpty(c);
    }

    struct RunError {};
    struct AddError {};

    void testTaskLifetime() {
        VmSyncCoordinator c;
        Task task(88);
        // Unarmed hooks left by partial installation only forward.
        unsigned calls = 0;
        CHECK(!c.executeAddTask(&c, &task, [&](void*, void*) { ++calls; return false; },
                                unexpected, unexpected, unexpected));
        c.executeTaskRun(&task, [&](void*) { ++calls; });
        CHECK(c.executeTaskDtor(&task, 7, [&](void* p, std::uint32_t f) {
            CHECK(f == 7);
            ++calls;
            return p;
        }) == &task);
        CHECK(calls == 3 && !c.stats.submitted && !c.stats.completedRun && !c.stats.completedDtor);

        arm(c);
        submit(c, task);
        c.active = false;
        // Cancel without Run. Reconstruct and enqueue at the same address
        // before returning from the original deleting destructor.
        CHECK(c.executeTaskDtor(&task, 1, [&](void* p, std::uint32_t flags) {
            CHECK(flags == 1 && p == &task && c.stats.completedDtor == 1);
            checkEmpty(c);
            std::destroy_at(&task);
            std::construct_at(&task, 99);
            submit(c, task);
            return p;
        }) == &task);
        CHECK(c.pendingTasks == 1 && c.liveTasks.at(&task).handle == 99 && c.pendingByHandle.at(99) == 1);

        Task another(99);
        submit(c, another);
        c.executeTaskRun(&task, [](void*) {});
        CHECK(c.executeTaskDtor(&task, 0, [](void* p, std::uint32_t) { return p; }) == &task);
        CHECK(!c.onTaskComplete(&task) && c.pendingByHandle.at(99) == 1);
        try {
            c.executeTaskRun(&another, [](void*) { throw RunError{}; });
            CHECK(false);
        } catch (const RunError&) {}
        CHECK(c.stats.completedRun == 2 && c.stats.completedDtor == 1);
        checkEmpty(c);
        CHECK(TryAcquireSRWLockExclusive(&c.questAliasLock));
        ReleaseSRWLockExclusive(&c.questAliasLock);

        CHECK(!c.executeAddTask(&c, &task, [](void*, void*) { return false; }, unexpected, unexpected, unexpected));
        checkEmpty(c);
        try {
            c.executeAddTask(&c, &task, [](void*, void*) -> bool { throw AddError{}; },
                             unexpected, unexpected, unexpected);
            CHECK(false);
        } catch (const AddError&) {}
        CHECK(c.stats.addFailed == 2);
        checkEmpty(c);

        // Failed origAddTask (both false return and exception) after intervening
        // completion + same-address / same-handle reuse must not erase the newer generation.
        CHECK(!c.executeAddTask(&c, &task, [&](void*, void* p) {
            CHECK(p == &task);
            c.executeTaskRun(&task, [](void*) {});
            std::destroy_at(&task);
            std::construct_at(&task, 105);
            submit(c, task);
            return false;
        }, unexpected, unexpected, unexpected));
        CHECK(c.pendingTasks == 1 && c.liveTasks.at(&task).handle == 105 && c.pendingByHandle.at(105) == 1);
        CHECK(c.onTaskComplete(&task));
        checkEmpty(c);

        try {
            c.executeAddTask(&c, &task, [&](void*, void* p) -> bool {
                CHECK(p == &task);
                c.executeTaskRun(&task, [](void*) {});
                std::destroy_at(&task);
                std::construct_at(&task, 105);
                submit(c, task);
                throw AddError{};
            }, unexpected, unexpected, unexpected);
            CHECK(false);
        } catch (const AddError&) {}
        CHECK(c.pendingTasks == 1 && c.liveTasks.at(&task).handle == 105 && c.pendingByHandle.at(105) == 1);
        CHECK(c.onTaskComplete(&task));
        checkEmpty(c);
    }

    void testAllocationFailure() {
        VmSyncCoordinator c;
        arm(c);
        Task keep(123), task(456);
        submit(c, keep);
        for (unsigned insertion : {1u, 2u}) {
            c.failInsertion = insertion;
            CHECK(!c.onTaskSubmit(&task, task.handle));
            CHECK(c.pendingTasks == 1 && c.stats.submitted == 1);
            CHECK(c.liveTasks.size() == 1 && c.liveTasks.at(&keep).handle == keep.handle);
            CHECK(c.pendingByHandle.size() == 1 && c.pendingByHandle.at(keep.handle) == 1);
        }
        CHECK(c.onTaskComplete(&keep));
        c.active = false;
        unsigned stage = 0;
        try {
            c.executeAddTask(&c, &task, unexpected, [&](void* p) {
                CHECK(p == &task && !tls_questDepth && stage++ == 0);
                checkEmpty(c);
                std::thread probe([&] {
                    CHECK(!TryAcquireSRWLockExclusive(&c.questAliasLock));
                    CHECK(TryAcquireSRWLockShared(&c.questAliasLock));
                    ReleaseSRWLockShared(&c.questAliasLock);
                });
                probe.join();
                throw RunError{};
            }, [&](void* p) {
                CHECK(p == &task && stage++ == 1);
                throw AddError{};
            }, [&](void* p, std::uint32_t flags) -> void* {
                CHECK(p == &task && flags == 1 && stage++ == 2);
                throw AddError{};
            });
            CHECK(false);
        } catch (const RunError&) {}
        CHECK(stage == 3 && c.stats.syncFallback == 1 && c.stats.submitted == 1);
        CHECK(TryAcquireSRWLockExclusive(&c.questAliasLock));
        ReleaseSRWLockExclusive(&c.questAliasLock);
        checkEmpty(c);

        stage = 0;
        CHECK(c.executeAddTask(&c, &task, unexpected, [&](void*) { CHECK(stage++ == 0); },
            [&](void*) { CHECK(stage++ == 1); }, [&](void* p, std::uint32_t flags) {
                CHECK(flags == 1 && stage++ == 2);
                return p;
            }));
        CHECK(stage == 3 && c.stats.syncFallback == 2);
        checkEmpty(c);
    }

    void testNullTask() {
        VmSyncCoordinator c;
        int ioTaskCount = 1;
        auto dtor = [&](void* p, std::uint32_t) {
            --ioTaskCount;
            return p;
        };
        CHECK(!c.executeAddTask(nullptr, nullptr, unexpected, unexpected, unexpected, dtor));
        arm(c);
        CHECK(!c.executeAddTask(&c, nullptr, unexpected, unexpected, unexpected, dtor));
        {
            QuestWriteGuard quest(c);
            CHECK(!c.executeAddTask(&c, nullptr, unexpected, unexpected, unexpected, dtor));
        }
        CHECK(ioTaskCount == 1 && c.stats.nullTasks == 3);
        CHECK(!c.stats.syncQuest && !c.stats.syncFallback && !c.stats.submitted);
        checkEmpty(c);
    }

    void testNestedQuest() {
        VmSyncCoordinator c;
        arm(c);
        Task pending(31), quest(31);
        submit(c, pending);
        {
            QuestWriteGuard construct(c);
            CHECK(tls_questDepth == 1 && tls_exclLockDepth == 1);
            c.beforeClearBoundInfo(31, unexpected, 1ms);
            CHECK(c.stats.unexpectedQuestPending == 1 && !c.stats.waits);
            CHECK(!c.checkUnexpectedQuestPending(32));
            {
                QuestWriteGuard clear(c);
                CHECK(tls_questDepth == 2 && tls_exclLockDepth == 2);
                SharedReadGuard read(c); // No recursive SRW acquisition.
                CHECK(c.onTaskComplete(&pending));
                c.active = false;
            }
            CHECK(tls_questDepth == 1 && tls_exclLockDepth == 1);
            QuestWriteGuard load(c);
            unsigned stage = 0;
            try {
                c.executeAddTask(&c, &quest, unexpected, [&](void*) {
                    CHECK(tls_questDepth == 2 && tls_exclLockDepth == 2 && stage++ == 0);
                    throw RunError{};
                }, [&](void*) { CHECK(stage++ == 1); }, [&](void* p, std::uint32_t flags) {
                    CHECK(flags == 1 && stage++ == 2);
                    return p;
                });
                CHECK(false);
            } catch (const RunError&) {}
            CHECK(stage == 3 && c.stats.syncQuest == 1);
        }
        CHECK(!tls_exclLockDepth && !tls_questDepth);
        {
            QuestWriteGuard idle(c);
            CHECK(tls_questDepth == 1 && !tls_exclLockDepth);
            // Nested SharedReadGuard inside idleWriter must not take L1(shared),
            // otherwise a subsequent nested QuestWriteGuard after active=true would self-deadlock.
            {
                SharedReadGuard nestedRead(c);
                c.active = true;
                QuestWriteGuard nestedWrite(c);
                CHECK(tls_questDepth == 2 && tls_exclLockDepth == 1);
            }
            CHECK(c.executeAddTask(&c, &quest, unexpected, [](void*) {}, [](void*) {},
                                   [](void* p, std::uint32_t) { return p; }));
        }
        CHECK(c.stats.syncQuest == 2 && !tls_exclLockDepth && !tls_questDepth);

        // Verify isQuestRecordFile FourCC filter used by onConstructObject.
        Byte fakeFile[0x290]{};
        CHECK(!isQuestRecordFile(nullptr) && !isQuestRecordFile(fakeFile));
        const std::uint32_t qust = 0x54535551u;
        std::memcpy(fakeFile + 0x284, &qust, sizeof(qust));
        CHECK(isQuestRecordFile(fakeFile));
        const std::uint32_t refr = 0x52464552u;
        std::memcpy(fakeFile + 0x284, &refr, sizeof(refr));
        CHECK(!isQuestRecordFile(fakeFile));
        checkEmpty(c);
    }

    void testWaitWarnings() {
        VmSyncCoordinator c;
        arm(c);
        Task task(0);
        submit(c, task);
        std::atomic<bool> trigger{}, finished{};
        std::thread worker([&] {
            await([&] { return trigger.load(); });
            CHECK(c.onTaskComplete(&task));
            finished = true;
        });
        c.waitForHandle(0, [&](std::uint64_t handle, unsigned count) {
            CHECK(!handle && count == 1);
            trigger = true;
            // Completion must be able to acquire L2 before the callback returns.
            await([&] { return finished.load(); });
            throw RunError{};
        }, 1ms);
        worker.join();
        checkEmpty(c);

        submit(c, task);
        const auto start = c.stats.timeouts.load();
        std::thread release([&] {
            await([&] { return c.stats.timeouts.load() >= start + 260; });
            CHECK(c.onTaskComplete(&task));
        });
        unsigned logs = 0;
        c.waitForHandle(0, [&](std::uint64_t, unsigned count) {
            CHECK(logs < 8 && count == (1u << logs));
            ++logs;
            throw RunError{};
        }, 0ms);
        release.join();
        CHECK(logs == 8 && c.stats.waits == 2);
        checkEmpty(c);
    }

    DWORD protection(const void* address) {
        MEMORY_BASIC_INFORMATION region{};
        CHECK(VirtualQuery(address, &region, sizeof(region)) == sizeof(region));
        return region.Protect;
    }

    void testRollbackOrder() {
        struct Batch {
            unsigned failAt;
            unsigned next{};
            unsigned writes{};
            unsigned refuse{};
        };
        struct Site {
            Batch& batch;
            unsigned index;
            bool install() {
                CHECK(index == batch.next++);
                batch.writes |= 1u << index;
                return index != batch.failAt;
            }
            bool rollback() {
                CHECK(index == --batch.next);
                if (batch.refuse & (1u << index)) return false;
                batch.writes &= ~(1u << index);
                return true;
            }
        };
        for (unsigned i = 0; i <= 7; ++i) {
            Batch b{i};
            Site code[]{{b, 0}, {b, 1}, {b, 2}};
            Site slots[]{{b, 3}, {b, 4}, {b, 5}, {b, 6}};
            const auto clean = installSites(code, slots);
            CHECK(!clean.rollbackFailedMask);
            if (i == 7) {
                CHECK(!clean.failedSite && b.writes == 0x7f && b.next == 7);
                continue;
            }
            CHECK(clean.failedSite == i + 1 && !b.writes && !b.next);
            b.refuse = 1u | (1u << i);
            const auto dirty = installSites(code, slots);
            CHECK(dirty.failedSite == i + 1 && dirty.rollbackFailedMask == b.refuse);
            CHECK(b.writes == b.refuse && !b.next);
        }
    }

    void testPatches() {
        SYSTEM_INFO info{};
        GetSystemInfo(&info);
        const auto page = info.dwPageSize;
        auto* mem = static_cast<Byte*>(VirtualAlloc(nullptr, 2 * page, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
        CHECK(mem);
        struct Release {
            Byte* mem;
            ~Release() { VirtualFree(mem, 0, MEM_RELEASE); }
        } release{mem};
        auto* code = mem + 6; // Same misalignment as the ClearBoundInfo call.
        auto* slot = mem + page;
        const auto addr = reinterpret_cast<std::uintptr_t>(code);
        const auto table = reinterpret_cast<std::uintptr_t>(slot);
        constexpr Word original{1, 2, 3, 4, 5, 6, 7, 8};
        constexpr Byte call[]{0xe8, 9, 10, 11, 12, 0x90};
        const auto before = reinterpret_cast<std::uintptr_t>(&testPatches);
        const auto after = reinterpret_cast<std::uintptr_t>(&testRollbackOrder);
        std::memcpy(code, original.data(), original.size());
        std::memcpy(slot, &before, sizeof(before));
        DWORD old{};
        CHECK(VirtualProtect(mem, page, PAGE_EXECUTE_READ, &old));
        CHECK(VirtualProtect(slot, page, PAGE_READONLY, &old));
        auto restored = [&] {
            return !std::memcmp(code, original.data(), original.size()) && protection(code) == PAGE_EXECUTE_READ;
        };
        for (const std::size_t len : {5u, 6u}) {
            TextPatchSite site{addr, original, std::span{call}.first(len)};
            CHECK(site.install() && !site.install());
            CHECK(protection(code) == PAGE_EXECUTE_READ && !std::memcmp(code, call, len));
            CHECK(!std::memcmp(code + len, original.data() + len, original.size() - len));
            CHECK(site.rollback() && site.rollback() && restored());
        }
        Word mismatch = original;
        ++mismatch.back();
        // SE 1.5.97 construct call starts three bytes before a cache-line boundary.
        auto* split = mem + 61;
        CHECK(VirtualProtect(split, 8, PAGE_EXECUTE_READWRITE, &old));
        std::memcpy(split, original.data(), original.size());
        CHECK(VirtualProtect(split, 8, PAGE_EXECUTE_READ, &old));
        const auto splitAddress = reinterpret_cast<std::uintptr_t>(split);
        TextPatchSite se{splitAddress, original, std::span{call}.first(5)};
        TextPatchSite reject{splitAddress, mismatch, std::span{call}.first(5)};
        CHECK(!reject.install() && se.install() && !std::memcmp(split, call, 5));
        CHECK(se.rollback() && !std::memcmp(split, original.data(), original.size()));
        CHECK(protection(split) == PAGE_EXECUTE_READ);
        TextPatchSite wrong{addr, mismatch, call};
        TextPatchSite empty{addr, original, {}};
        TextPatchSite full{addr, original, original};
        TextPatchSite crossing{table - 7, original, call};
        CHECK(!wrong.install() && wrong.rollback() && !empty.install() && !full.install());
        CHECK(!crossing.install() && restored());

        auto denyWrite = [](void*, SIZE_T, DWORD, DWORD*) -> BOOL { return FALSE; };
        auto denyRestore = [](void* p, SIZE_T size, DWORD prot, DWORD* previous) -> BOOL {
            if (prot == PAGE_EXECUTE_READ || prot == PAGE_READONLY) return FALSE;
            return VirtualProtect(p, size, prot, previous);
        };
        auto failFlush = [](HANDLE, const void*, SIZE_T) -> BOOL { return FALSE; };
        TextPatchSite faulted{addr, original, call};
        CHECK(!faulted.install(denyWrite) && faulted.rollback() && restored());
        CHECK(!faulted.install(denyRestore) && protection(code) == PAGE_EXECUTE_READWRITE);
        CHECK(!faulted.rollback(denyWrite) && faulted.rollback() && restored());
        CHECK(!faulted.install(VirtualProtect, failFlush) && faulted.rollback() && restored());

        // Simulate an intervening owner sharing the same 4KiB page across two installed sites.
        auto* code2 = mem + 32;
        const auto addr2 = reinterpret_cast<std::uintptr_t>(code2);
        CHECK(VirtualProtect(code2, 8, PAGE_EXECUTE_READWRITE, &old));
        std::memcpy(code2, original.data(), original.size());
        CHECK(VirtualProtect(code2, 8, PAGE_EXECUTE_READ, &old));
        TextPatchSite first{addr, original, call};
        TextPatchSite second{addr2, original, call};
        CHECK(first.install() && second.install());
        CHECK(VirtualProtect(code2, 8, PAGE_EXECUTE_READWRITE, &old));
        code2[7] ^= 1;
        // Reverse rollback: second hits CAS mismatch (keeps RWX), then first succeeds CAS
        // on the same page and must ALSO preserve the intervening owner's RWX protection.
        CHECK(!second.rollback() && code2[7] == (original[7] ^ 1) && code2[0] == call[0]);
        CHECK(protection(code2) == PAGE_EXECUTE_READWRITE);
        CHECK(first.rollback() && !std::memcmp(code, original.data(), original.size()));
        CHECK(protection(code) == PAGE_EXECUTE_READWRITE);
        code2[7] ^= 1;
        CHECK(VirtualProtect(code2, 8, PAGE_EXECUTE_READ, &old));
        CHECK(second.rollback() && restored() && !std::memcmp(code2, original.data(), original.size()));

        // CAS failure paired with restore failure must leave restorePending recoverable via rollback().
        VtablePatchSite mismatchRestore{table, after, before};
        CHECK(!mismatchRestore.install(denyRestore) && protection(slot) == PAGE_READWRITE);
        CHECK(mismatchRestore.rollback() && protection(slot) == PAGE_READONLY);

        static unsigned protections;
        protections = 0;
        auto audit = [](void* p, SIZE_T size, DWORD prot, DWORD* previous) -> BOOL {
            CHECK(size == 8 && prot == ((protections++ & 1) ? PAGE_READONLY : PAGE_READWRITE));
            return VirtualProtect(p, size, prot, previous);
        };
        VtablePatchSite wrongSlot{table, after, before};
        CHECK(!wrongSlot.install(audit) && wrongSlot.rollback(audit));
        CHECK(!std::memcmp(slot, &before, sizeof(before)) && protection(slot) == PAGE_READONLY);
        VtablePatchSite vtable{table, before, after};
        CHECK(vtable.install(audit) && protection(slot) == PAGE_READONLY);
        CHECK(!std::memcmp(slot, &after, sizeof(after)));
        CHECK(vtable.rollback(audit) && protections == 6);
        CHECK(!vtable.install(denyRestore) && protection(slot) == PAGE_READWRITE);
        CHECK(vtable.rollback(audit) && protections == 8);
        CHECK(!std::memcmp(slot, &before, sizeof(before)) && protection(slot) == PAGE_READONLY);
        testRollbackOrder();
    }

    void testDataLoadedDrain() {
        VmSyncCoordinator c;
        arm(c);
        Task a(9), b(10);
        submit(c, a);
        submit(c, b);
        std::barrier phase(2);
        std::thread worker([&] {
            c.executeTaskRun(&a, [&](void*) {
                phase.arrive_and_wait();
                phase.arrive_and_wait();
            });
            phase.arrive_and_wait();
            phase.arrive_and_wait();
            c.executeTaskRun(&b, [](void*) {});
        });
        phase.arrive_and_wait();
        c.active.store(false, std::memory_order_release);
        CHECK(c.armed && c.pendingTasks == 2 && c.shouldLockWrite());
        CHECK(!TryAcquireSRWLockExclusive(&c.questAliasLock));
        CHECK(!TryAcquireSRWLockExclusive(&c.admission));
        phase.arrive_and_wait();
        phase.arrive_and_wait();
        CHECK(c.pendingTasks == 1 && c.shouldLockWrite());
        {
            QuestWriteGuard write(c);
            CHECK(tls_exclLockDepth == 1);
            phase.arrive_and_wait();
            std::this_thread::yield();
            CHECK(c.pendingTasks == 1);
        }
        worker.join();
        CHECK(c.armed && !c.shouldLockWrite() && c.stats.completedRun == 2);
        checkEmpty(c);
    }
}

int main() {
    struct Test { const char* name; void (*run)(); };
    constexpr Test tests[]{
        {"Quest alias stress", testAliasStress},
        {"active transitions", testActiveTransitions},
        {"same-handle wait and non-inserting lookup", testHandleWait},
        {"cancellation, idempotence, ABA and failed handoff", testTaskLifetime},
        {"allocation rollback and synchronous cleanup", testAllocationFailure},
        {"null task", testNullTask},
        {"nested Quest writes", testNestedQuest},
        {"unlocked warning callback and rate limit", testWaitWarnings},
        {"text, vtable CAS and seven-site rollback", testPatches},
        {"DataLoaded drain", testDataLoadedDrain}
    };
    for (const auto& test : tests) {
        test.run();
        CHECK(!unexpectedCalls);
        CHECK(!tls_questDepth && !tls_exclLockDepth);
        std::printf("PASS %s\n", test.name);
        std::fflush(stdout);
    }
    std::printf("StartupVMSync: %zu tests PASS\n", std::size(tests));
}
