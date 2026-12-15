// Compile the actual detours, probe and installer without the SKSE entry points.
#define ACTIVE_TOOLHELP_FAST_TEST
#include "../startup/toolhelp/ActiveToolhelpFast.cpp"

#include <algorithm>
#include <barrier>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <vector>

namespace {
    [[noreturn]] void fail(int line, const char* condition, DWORD error) {
        std::fprintf(stderr, "FAIL line %d: %s (LastError=%lu)\n", line, condition, error);
        std::exit(1);
    }

#define CHECK(expr) do { if (!(expr)) fail(__LINE__, #expr, GetLastError()); } while (false)

    void checkEmpty() {
        CHECK(g_cache->liveCount.load() == 0);
        for (const auto& slot : g_cache->slots) {
            CHECK((slot.state.load() & SnapshotCache::kLowBits) == 0);
            CHECK(slot.handle.load() == nullptr);
        }
    }

    HANDLE snapshot(DWORD flags = TH32CS_SNAPTHREAD) {
        const HANDLE h = CreateToolhelp32Snapshot(flags, 0);
        CHECK(validHandle(h));
        return h;
    }

    HANDLE duplicate(HANDLE source, DWORD access = 0, DWORD options = DUPLICATE_SAME_ACCESS) {
        HANDLE result{};
        CHECK(DuplicateHandle(GetCurrentProcess(), source, GetCurrentProcess(), &result, access, FALSE, options));
        CHECK(validHandle(result));
        return result;
    }

    // Hold intervening allocations to avoid repeatedly drawing the same free
    // handle. Never assume that the first allocation reuses the desired number.
    HANDLE reuseNumber(HANDLE source, HANDLE number, DWORD access = 0) {
        std::vector<HANDLE> held;
        HANDLE h{};
        do {
            CHECK(held.size() < 16384);
            h = duplicate(source, access, access ? 0 : DUPLICATE_SAME_ACCESS);
            if (h != number) held.push_back(h);
        } while (h != number);
        for (auto other : held) CHECK(CloseHandle(other));
        return h;
    }

    bool equalEntry(const THREADENTRY32& a, const THREADENTRY32& b) {
        return std::memcmp(&a, &b, sizeof(a)) == 0;
    }

    using Rows = std::vector<THREADENTRY32>;

    Rows nativeRows(HANDLE h) {
        Rows rows;
        THREADENTRY32 te{sizeof(te)};
        CHECK(g_original.first(h, &te));
        do {
            rows.push_back(te);
        } while (g_original.next(h, &te));
        CHECK(GetLastError() == ERROR_NO_MORE_FILES);
        return rows;
    }

    void testHeader() {
        CHECK(!validateSectionHeader(0x1000, 1, 0x2000));
        CHECK(!validateSectionHeader(63, 0, 64));
        CHECK(!validateSectionHeader(64, 0, 63));
        CHECK(validateSectionHeader(64, 0, 64));
        CHECK(validateSectionHeader(92, 1, 64));
        CHECK(!validateSectionHeader(91, 1, 64));
        CHECK(!validateSectionHeader(4096, UINT32_MAX, 64));
        CHECK(!validateSectionHeader(4096, 1, UINT64_MAX));
        CHECK(!validateSectionHeader(SIZE_MAX, 1, UINT64_MAX - 27));
        CHECK(validateSectionHeader(SIZE_MAX, 1, UINT64_MAX - 28));
        constexpr auto maxBytes = sizeof(THREADENTRY32) * UINT32_MAX;
        CHECK(validateSectionHeader(64 + maxBytes, UINT32_MAX, 64));
        CHECK(!validateSectionHeader(63 + maxBytes, UINT32_MAX, 64));
    }

    void testParity() {
        constexpr DWORD cases[]{TH32CS_SNAPTHREAD, TH32CS_SNAPALL, TH32CS_INHERIT | TH32CS_SNAPTHREAD};
        for (const DWORD flags : cases) {
            const auto cached = g_cache->stats.snapsCached.load();
            const auto first = g_cache->stats.firstHits.load();
            const auto next = g_cache->stats.nextHits.load();
            const HANDLE h = snapshot(flags);
            CHECK(g_cache->stats.snapsCached.load() == cached + 1);
            if (flags & TH32CS_INHERIT) {
                DWORD handleFlags{};
                CHECK(GetHandleInformation(h, &handleFlags) && (handleFlags & HANDLE_FLAG_INHERIT));
            }
            // Use the trampolines on this exact snapshot so thread churn between
            // snapshots cannot mask a mismatch or cause a false failure.
            const auto expected = nativeRows(h);
            THREADENTRY32 te{sizeof(te)};
            CHECK(Thread32First(h, &te) && equalEntry(te, expected.front()));
            PROCESSENTRY32W process{sizeof(process)};
            if (flags & TH32CS_SNAPPROCESS) CHECK(Process32FirstW(h, &process));
            for (size_t i = 1; i < expected.size(); ++i) {
                CHECK(Thread32Next(h, &te) && equalEntry(te, expected[i]));
            }
            CHECK(!Thread32Next(h, &te) && GetLastError() == ERROR_NO_MORE_FILES);
            CHECK(equalEntry(te, expected.back()));
            if (flags & TH32CS_SNAPPROCESS) CHECK(Process32NextW(h, &process));
            CHECK(g_cache->stats.firstHits.load() == first + 1);
            CHECK(g_cache->stats.nextHits.load() == next + expected.size());
            CHECK(CloseHandle(h));
            checkEmpty();
            std::printf("  flags=0x%08lx identical=%zu\n", flags, expected.size());
        }
        const auto total = g_cache->stats.snapsTotal.load();
        const HANDLE processOnly = snapshot(TH32CS_SNAPPROCESS);
        CHECK(g_cache->stats.snapsTotal.load() == total);
        CHECK(CloseHandle(processOnly));
    }

    void testDuplicate() {
        const HANDLE h1 = snapshot();
        const HANDLE h2 = duplicate(h1);
        const auto expected = nativeRows(h1);
        CHECK(expected.size() > 3);
        THREADENTRY32 te{sizeof(te)};
        CHECK(Thread32First(h1, &te) && equalEntry(te, expected[0]));
        CHECK(Thread32Next(h2, &te) && equalEntry(te, expected[1]));
        CHECK(Thread32Next(h1, &te) && equalEntry(te, expected[2]));
        CHECK(CloseHandle(h1));
        checkEmpty();
        for (size_t i = 3; i < expected.size(); ++i) {
            CHECK(Thread32Next(h2, &te) && equalEntry(te, expected[i]));
        }
        CHECK(!Thread32Next(h2, &te) && GetLastError() == ERROR_NO_MORE_FILES);
        CHECK(CloseHandle(h2));
    }

    void testReducedAccess() {
        const HANDLE h1 = snapshot();
        const HANDLE h2 = duplicate(h1);
        THREADENTRY32 first{sizeof(first)}, expected{sizeof(expected)}, te{sizeof(te)};
        CHECK(g_original.first(h2, &first) && g_original.next(h2, &expected));
        CHECK(Thread32First(h1, &te) && equalEntry(te, first));
        CHECK(g_cache->nt.close(h1) == 0);
        const HANDLE ro = reuseNumber(h2, h1, SECTION_MAP_READ);
        CHECK(ro == h1 && g_cache->nt.compareObjects(ro, h2) == 0);
        PUBLIC_OBJECT_BASIC_INFORMATION info{};
        CHECK(g_cache->nt.queryObject(ro, ObjectBasicInformation, &info, sizeof(info), nullptr) == 0);
        CHECK(info.GrantedAccess == SECTION_MAP_READ);
        CHECK(g_cache->liveCount.load() == 1);
        const auto rejects = g_cache->stats.accessRejects.load();
        SetLastError(0);
        const BOOL ok = Thread32Next(ro, &te);
        const DWORD error = GetLastError();
        CHECK(!ok && error == ERROR_ACCESS_DENIED);
        CHECK(g_cache->stats.accessRejects.load() == rejects + 1);
        checkEmpty();
        CHECK(Thread32Next(h2, &te) && equalEntry(te, expected));
        CHECK(CloseHandle(ro) && CloseHandle(h2));
        std::printf("  same number, same object, access=0x%lx Next=%d error=%lu\n", info.GrantedAccess, ok, error);
    }

    void testBypassClose() {
        const auto evictions = g_cache->stats.staleEvicts.load();
        HANDLE h = snapshot();
        const HANDLE event = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        CHECK(event);
        THREADENTRY32 te{sizeof(te)};
        CHECK(!g_original.next(event, &te));
        const auto eventError = GetLastError();
        CHECK(g_cache->nt.close(h) == 0);
        const HANDLE reusedEvent = reuseNumber(event, h);
        CHECK(reusedEvent == h && g_cache->liveCount.load() == 1);
        CHECK(!Thread32Next(reusedEvent, &te) && GetLastError() == eventError);
        CHECK(g_cache->stats.staleEvicts.load() == evictions + 1);
        checkEmpty();
        CHECK(CloseHandle(reusedEvent) && CloseHandle(event));

        h = snapshot();
        const HANDLE fresh = snapshot();
        THREADENTRY32 expected{sizeof(expected)};
        CHECK(Thread32First(h, &te));
        CHECK(g_original.first(fresh, &expected));
        const HANDLE kept = duplicate(h);
        // A same-process close-and-duplicate may immediately return h itself.
        // Use the close-only form so the number is free for the other section.
        CHECK(g_cache->nt.duplicateObject(GetCurrentProcess(), h, nullptr, nullptr, 0, 0,
                                          DUPLICATE_CLOSE_SOURCE) == 0);
        const HANDLE reusedSnapshot = reuseNumber(fresh, h);
        CHECK(reusedSnapshot == h && g_cache->liveCount.load() == 2);
        CHECK(g_cache->nt.compareObjects(kept, reusedSnapshot) != 0);
        CHECK(Thread32First(reusedSnapshot, &te) && equalEntry(te, expected));
        CHECK(g_cache->stats.staleEvicts.load() == evictions + 2);
        CHECK(g_cache->liveCount.load() == 1);
        CHECK(CloseHandle(reusedSnapshot) && CloseHandle(kept) && CloseHandle(fresh));
        checkEmpty();
    }

    __declspec(noinline) DWORD faultingNext(HANDLE h, THREADENTRY32* ro) {
        __try {
            Thread32Next(h, ro);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            return GetExceptionCode();
        }
        return 0;
    }

    void testSeh() {
        const HANDLE h = snapshot();
        THREADENTRY32 te{sizeof(te)}, expected{sizeof(expected)};
        CHECK(g_original.first(h, &te) && g_original.next(h, &te) && g_original.next(h, &expected));
        CHECK(Thread32First(h, &te));
        auto* ro = static_cast<THREADENTRY32*>(
            VirtualAlloc(nullptr, sizeof(te), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
        CHECK(ro);
        ro->dwSize = sizeof(te);
        DWORD old{};
        CHECK(VirtualProtect(ro, sizeof(te), PAGE_READONLY, &old));
        const auto hits = g_cache->stats.nextHits.load();
        const auto code = faultingNext(h, ro);
        CHECK(code == EXCEPTION_ACCESS_VIOLATION);
        CHECK(g_cache->stats.nextHits.load() == hits + 1);
        CHECK(VirtualFree(ro, 0, MEM_RELEASE));
        CHECK(Thread32Next(h, &te) && equalEntry(te, expected));
        CHECK(CloseHandle(h));
        checkEmpty();
        std::printf("  Next exception=0x%08lx cursor advanced, all slots empty\n", code);
    }

    __declspec(noinline) DWORD tryProtectedClose(HANDLE h, BOOL& result) {
        __try {
            result = CloseHandle(h);
        } __except (EXCEPTION_EXECUTE_HANDLER) {
            return GetExceptionCode();
        }
        return 0;
    }

    void testProtected() {
        const HANDLE h = snapshot();
        THREADENTRY32 te{sizeof(te)}, expected{sizeof(expected)};
        CHECK(g_original.first(h, &te) && g_original.next(h, &expected));
        CHECK(Thread32First(h, &te));
        CHECK(SetHandleInformation(h, HANDLE_FLAG_PROTECT_FROM_CLOSE, HANDLE_FLAG_PROTECT_FROM_CLOSE));
        BOOL closed = FALSE;
        const auto code = tryProtectedClose(h, closed);
        CHECK(!closed);
        checkEmpty();
        CHECK(Thread32Next(h, &te) && equalEntry(te, expected));
        CHECK(SetHandleInformation(h, HANDLE_FLAG_PROTECT_FROM_CLOSE, 0));
        CHECK(CloseHandle(h));
        std::printf("  debugger=%d protected CloseHandle=%d exception=0x%08lx\n", IsDebuggerPresent(), closed, code);
    }

    void testErrors() {
        NTSTATUS (NTAPI* lastStatus)(){};
        CHECK(resolveProc(GetModuleHandleW(L"ntdll.dll"), "RtlGetLastNtStatus", lastStatus));
        const HANDLE h = snapshot();
        const auto first = g_cache->stats.firstHits.load();
        const auto next = g_cache->stats.nextHits.load();
        DWORD invalidError{}, invalidStatus{};
        for (auto fn : {&Thread32First, &Thread32Next}) {
            auto invalid = [&](LPTHREADENTRY32 out) {
                SetLastError(0);
                const BOOL ok = fn(h, out);
                invalidError = GetLastError();
                invalidStatus = static_cast<DWORD>(lastStatus());
                CHECK(!ok && invalidError == ERROR_BAD_LENGTH && invalidStatus == 0xC0000004u);
            };
            invalid(nullptr);
            for (DWORD size : {0u, 24u, 32u}) {
                THREADENTRY32 te{size};
                invalid(&te);
            }
        }
        CHECK(g_cache->stats.firstHits.load() == first && g_cache->stats.nextHits.load() == next);
        THREADENTRY32 te{sizeof(te)};
        constexpr DWORD sentinel = 0x12345;
        SetLastError(sentinel);
        CHECK(Thread32First(h, &te) && GetLastError() == sentinel);
        SetLastError(sentinel);
        CHECK(Thread32Next(h, &te) && GetLastError() == sentinel);
        while (Thread32Next(h, &te)) {}
        const DWORD endError = GetLastError();
        CHECK(endError == ERROR_NO_MORE_FILES);
        CHECK(CloseHandle(h));
        std::printf("  invalid inputs error=%lu status=0x%08lx success=0x%lx EOF=%lu\n",
                    invalidError, invalidStatus, sentinel, endError);
    }

    void testEmptyView() {
        // A pagefile-backed section passes the same map, validation, ownership
        // transfer, access check and SEH path as a real Toolhelp handle.
        const HANDLE h = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, 64, nullptr);
        CHECK(validHandle(h));
        auto* bytes = static_cast<std::byte*>(MapViewOfFile(h, FILE_MAP_WRITE, 0, 0, 64));
        CHECK(bytes);
        const uint64_t offset = 64;
        std::memcpy(bytes + 0x28, &offset, sizeof(offset));
        CHECK(UnmapViewOfFile(bytes));
        CHECK(g_cache->insert(h));
        const auto first = g_cache->stats.firstHits.load();
        const auto next = g_cache->stats.nextHits.load();
        THREADENTRY32 te;
        std::memset(&te, 0xAB, sizeof(te));
        te.dwSize = sizeof(te);
        const auto sentinel = te;
        const THREADENTRY32 zero{sizeof(te)};
        SetLastError(0);
        CHECK(!Thread32First(h, &te) && GetLastError() == ERROR_NO_MORE_FILES);
        CHECK(equalEntry(te, zero));
        te = sentinel;
        SetLastError(0);
        CHECK(!Thread32Next(h, &te) && GetLastError() == ERROR_NO_MORE_FILES);
        CHECK(equalEntry(te, sentinel));
        CHECK(g_cache->stats.firstHits.load() == first + 1 && g_cache->stats.nextHits.load() == next + 1);
        CHECK(CloseHandle(h));
        checkEmpty();
    }

    void installUnderLoad() {
        constexpr size_t workers = 4;
        std::array<std::thread, workers> threads;
        std::atomic<unsigned> ready{}, active{};
        std::atomic<bool> stop{};
        for (auto& thread : threads) {
            thread = std::thread([&] {
                bool announced = false;
                bool confirmed = false;
                while (!stop.load()) {
                    const bool armed = g_armed.load();
                    const HANDLE h = snapshot();
                    THREADENTRY32 te{sizeof(te)};
                    CHECK(Thread32First(h, &te) && Thread32Next(h, &te));
                    CHECK(CloseHandle(h));
                    for (int i = 0; i < 32; ++i) {
                        auto event = CreateEventW(nullptr, FALSE, FALSE, nullptr);
                        CHECK(event && CloseHandle(event));
                    }
                    if (!announced) {
                        announced = true;
                        ++ready;
                    }
                    if (armed && !confirmed) {
                        confirmed = true;
                        ++active;
                    }
                }
            });
        }
        while (ready.load() < workers) std::this_thread::yield();
        double probeMs{};
        if (const auto error = installHooks(probeMs)) fail(__LINE__, error, GetLastError());
        CHECK(g_armed.load());
        while (active.load() < workers) std::this_thread::yield();
        stop.store(true);
        for (auto& thread : threads) thread.join();
        CHECK(g_cache->stats.snapsCached.load() >= workers);
        CHECK(g_cache->stats.closeDetaches.load() >= workers);
        checkEmpty();
        std::printf("  installation workers=%zu armed=1 probeMs=%.3f\n", workers, probeMs);
    }

    void testConcurrency() {
        constexpr size_t workers = 8;
        constexpr size_t perWorker = 8;
        const auto full = g_cache->stats.fullMisses.load();
        const HANDLE shared = snapshot();
        auto expected = nativeRows(shared);
        THREADENTRY32 first{sizeof(first)};
        CHECK(Thread32First(shared, &first) && equalEntry(first, expected.front()));
        std::array<Rows, workers> batches;
        std::array<std::thread, workers> threads;
        std::barrier sync(workers);
        for (size_t i = 0; i < workers; ++i) {
            threads[i] = std::thread([&, i] {
                auto& rows = batches[i];
                THREADENTRY32 te{sizeof(te)};
                sync.arrive_and_wait();
                while (Thread32Next(shared, &te)) rows.push_back(te);
                CHECK(GetLastError() == ERROR_NO_MORE_FILES);

                // Hold exactly 65 handles across both barriers. All must
                // enumerate, including the one forced down the native path.
                std::array<HANDLE, perWorker> held{};
                for (auto& h : held) h = snapshot();
                sync.arrive_and_wait();
                CHECK(g_cache->liveCount.load() == 64);
                CHECK(g_cache->stats.fullMisses.load() == full + 1);
                size_t misses = 0;
                for (auto h : held) {
                    const auto slot = g_cache->tryAcquireByHandle(h);
                    if (slot) g_cache->releaseSlot(*slot);
                    else ++misses;
                    CHECK(Thread32First(h, &te) && Thread32Next(h, &te));
                    if (!slot) {
                        while (Thread32Next(h, &te)) {}
                        CHECK(GetLastError() == ERROR_NO_MORE_FILES);
                    }
                }
                CHECK(misses <= 1);
                sync.arrive_and_wait();
                for (size_t j = 0; j < held.size(); ++j) {
                    if (j % 2) CHECK(CloseHandle(held[j]));
                    else CHECK(g_cache->nt.close(held[j]) == 0);
                }
                for (size_t j = 0; j < 16; ++j) {
                    const HANDLE h = snapshot();
                    CHECK(Thread32First(h, &te));
                    while (Thread32Next(h, &te)) {}
                    CHECK(GetLastError() == ERROR_NO_MORE_FILES);
                    if ((i + j) % 2) CHECK(CloseHandle(h));
                    else CHECK(g_cache->nt.close(h) == 0);
                }
            });
        }
        for (auto& thread : threads) thread.join();
        Rows actual{first};
        for (auto& batch : batches) actual.insert(actual.end(), batch.begin(), batch.end());
        auto byId = [](const auto& a, const auto& b) { return a.th32ThreadID < b.th32ThreadID; };
        std::sort(actual.begin(), actual.end(), byId);
        std::sort(expected.begin(), expected.end(), byId);
        CHECK(actual.size() == expected.size() && std::equal(actual.begin(), actual.end(), expected.begin(), equalEntry));

        // No subsequent Win32 close or new snapshot to trigger lazy eviction.
        CHECK(g_cache->nt.close(shared) == 0);
        const auto retained = g_cache->liveCount.load();
        CHECK(retained > 0 && retained <= 64);
        const auto reclaims = g_cache->stats.reclaims.load();
        g_cache->reclaimStaleSlots();
        CHECK(g_cache->stats.reclaims.load() == reclaims + retained);
        checkEmpty();
        std::printf("  workers=%zu shared rows=%zu fullMisses=%llu retained=%u reclaimed=%u live=0 empty=64\n",
                    workers, actual.size(), g_cache->stats.fullMisses.load() - full, retained, retained);
    }

    struct Benchmark {
        double ms{};
        double rows{};
    };

    Benchmark runBenchmark() {
        constexpr size_t rounds = 10;
        size_t rows = 0;
        const auto start = Clock::now();
        for (size_t i = 0; i < rounds; ++i) {
            const HANDLE h = snapshot();
            THREADENTRY32 te{sizeof(te)};
            CHECK(Thread32First(h, &te));
            do {
                ++rows;
            } while (Thread32Next(h, &te));
            CHECK(GetLastError() == ERROR_NO_MORE_FILES);
            CHECK(CloseHandle(h));
        }
        const auto elapsed = std::chrono::duration<double, std::milli>(Clock::now() - start);
        return {elapsed.count() / rounds, static_cast<double>(rows) / rounds};
    }

    double closeNs() {
        const HANDLE event = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        CHECK(event);
        // Keep object creation, duplication and final destruction out of the timer.
        std::array<HANDLE, 4096> handles{};
        constexpr size_t rounds = 10;
        Clock::duration elapsed{};
        for (size_t i = 0; i < rounds; ++i) {
            for (auto& h : handles) h = duplicate(event);
            const auto start = Clock::now();
            for (auto h : handles) CHECK(CloseHandle(h));
            elapsed += Clock::now() - start;
        }
        CHECK(CloseHandle(event));
        return std::chrono::duration<double, std::nano>(elapsed).count() / (rounds * handles.size());
    }

    void testPerformance(Benchmark native, double nativeClose) {
        const auto cached = g_cache->stats.snapsCached.load();
        const auto hooked = runBenchmark();
        CHECK(g_cache->stats.snapsCached.load() == cached + 10);
        checkEmpty();
        const auto empty = closeNs();
        const HANDLE live = snapshot();
        CHECK(g_cache->liveCount.load() == 1);
        const auto busy = closeNs();
        CHECK(g_cache->liveCount.load() == 1);
        CHECK(CloseHandle(live));
        std::printf("  10 runs native=%.3f ms/call (%.1f threads) hooked=%.3f ms/call (%.1f threads) speedup=%.2fx\n",
                    native.ms, native.rows, hooked.ms, hooked.rows, native.ms / hooked.ms);
        std::printf("  CloseHandle ns/call native=%.2f live=0 %.2f (%+.2f) live=1 %.2f (%+.2f)\n",
                    nativeClose, empty, empty - nativeClose, busy, busy - nativeClose);
    }
}

int main() {
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    const auto native = runBenchmark();
    const auto nativeClose = closeNs();
    installUnderLoad();
    unsigned passed = 0;
    auto run = [&](const char* name, auto test) {
        CHECK(g_armed.load());
        test();
        checkEmpty();
        std::printf("PASS %02u %s\n", ++passed, name);
    };
    run("header bounds", testHeader);
    run("native parity, SNAPALL, inheritance, process cursor", testParity);
    run("duplicate shared cursor", testDuplicate);
    run("same-object reduced access reuse", testReducedAccess);
    run("NtClose and DUPLICATE_CLOSE_SOURCE stale eviction", testBypassClose);
    run("read-only output SEH and slot cleanup", testSeh);
    run("protected close and cursor continuity", testProtected);
    run("LastError and last NT status", testErrors);
    run("empty section cache hits", testEmptyView);
    run("concurrent installation, shared Next, saturation and reclamation", testConcurrency);
    run("enumeration and CloseHandle benchmarks", [&] { testPerformance(native, nativeClose); });
    std::printf("%u/11 passed\n", passed);
    return passed == 11 ? 0 : 1;
}
