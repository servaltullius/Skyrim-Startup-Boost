// SPDX-License-Identifier: GPL-3.0-or-later
// cl /W4 /O2 /EHsc /std:c++23preview tests\FastFind.cpp
// FASTFIND_HOST_HOOKS additionally exercises the real ANSI bridge in this test
// process with the prepared tree's thooklib. No VFS instance or game required.
#ifdef FASTFIND_HOST_HOOKS
#include <hooklib.h>
#include <ttrampolinepool.h>
#include <spdlog/sinks/null_sink.h>
#endif

#include "../startup/fastfind/FastFind.h"
#include <barrier>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <unordered_set>

namespace {
using namespace startup::fastfind;
using Wide = WIN32_FIND_DATAW;
using Ansi = WIN32_FIND_DATAA;
constexpr DWORD sentinel = 0x12345678;

#define CHECK(test) do { if (!(test)) { \
    const DWORD error = GetLastError(); \
    std::fprintf(stderr, "%s(%d) failed: %s (error %lu)\n", __FILE__, __LINE__, #test, error); \
    std::abort(); \
} } while (false)

Wide row(std::wstring_view name) {
    Wide data{};
    Metadata info{};
    info.attributes = FILE_ATTRIBUTE_ARCHIVE;
    info.creation = {1, 2};
    info.access = {3, 4};
    info.write = {5, 6};
    info.size.QuadPart = 0x1122334455667788ull;
    CHECK(convert(info, name, data));
    return data;
}

void arguments() {
    CHECK(selectMode(0, 0) == 0 && selectMode(1, 1) == 0 && selectMode(-1, 1) == 0);
    CHECK(selectMode(1, 0) == 1 && selectMode(0, 1) == 2);
    CHECK(supported(FindExInfoStandard, FindExSearchNameMatch, nullptr, 0));
    CHECK(supported(FindExInfoBasic, FindExSearchNameMatch, nullptr, FIND_FIRST_EX_LARGE_FETCH));
    CHECK(!supported(FindExInfoMaxInfoLevel, FindExSearchNameMatch, nullptr, 0));
    CHECK(!supported(FindExInfoBasic, FindExSearchLimitToDirectories, nullptr, 0));
    CHECK(!supported(FindExInfoStandard, FindExSearchNameMatch, &sentinel, 0));
    CHECK(!supported(FindExInfoStandard, FindExSearchNameMatch, nullptr, FIND_FIRST_EX_CASE_SENSITIVE));
    std::wstring path, name;
    std::wstring cwd;
    CHECK(directory("data/textures/*", path, cwd) && !cwd.empty() && path.ends_with(L"\\data\\textures"));
    wchar_t physical[MAX_PATH]{};
    CHECK(GetFullPathNameW(L".", MAX_PATH, physical, nullptr) && sameCwd(cwd, physical));
    CHECK(sameCwd(L"X:\\Game\\Data\\", L"x:\\GAME\\data"));
    CHECK(sameCwd(L"X:\\", L"x:\\") && !sameCwd(L"X:\\", L"X:"));
    CHECK(!sameCwd(L"X:\\Game\\Data", L"X:\\Game"));
    CHECK(!sameCwd(L"X:\\Game\\Data", L"X:\\Game\\Mods"));
    CHECK(directory(L"X:\\Data\\Music\\*.*", path, cwd) && cwd.empty() && path == L"X:\\Data\\Music");
    CHECK(directory(R"(Data\meshes\\*)", path, cwd) && !cwd.empty() && path.ends_with(LR"(\Data\meshes)"));
    CHECK(directory(LR"(dir\\*.*)", path, cwd) && !cwd.empty() && path.ends_with(LR"(\dir)"));
    CHECK(directory(LR"(C:\dir\sub\\*)", path, cwd) && cwd.empty() && path == LR"(C:\dir\sub)");
    CHECK(!directory(static_cast<const char*>(nullptr), path, cwd));
    for (auto bad : {L"", LR"(\\?\C:\dir\*)", LR"(\\server\share\*)", LR"(C:rel\*)", LR"(1:\dir\*)",
                     L"\\Data\\*", L"data\\*.nif", L"data\\*\\*", L"data\\",
                     LR"(Data\\meshes\\*)", LR"(dir\\\*)", LR"(C:\*)", LR"(C:\\*)", LR"(dir\\)",
                     LR"(a\b\.\*)", LR"(a\b\..\*)", LR"(dir.\*)", LR"(dir \*)", LR"(dir.\sub\*)",
                     LR"(dir \sub\*)", L"Data\\\\meshes\\sub\\*.*", L"data//textures/*"})
        CHECK(!directory(bad, path, cwd));
    CHECK(!directory("data\\\x80\\*", path, cwd));
    CHECK(!directory((std::wstring(MAX_PATH - 2, L'x') + L"\\*").c_str(), path, cwd));
    path = L"F:\\mods\\a\\textures\\";
    CHECK(normalizeLink(path) && path == L"F:\\mods\\a\\textures");
    path += L"\\sky\\";
    CHECK(splitLink(path, name) && path == L"F:\\mods\\a\\textures" && name == L"sky");
    path += L"\\sky\\.";
    CHECK(!normalizeLink(path) && !splitLink(path, name));
    path += L"\\";
    CHECK(!normalizeLink(path) && !splitLink(path, name));
    Metadata info{};
    Wide data{};
    data.cAlternateFileName[0] = L'X';
    CHECK(convert(info, L"long filename.ext", data) && !data.cAlternateFileName[0]);
    CHECK(!convert(info, std::wstring(MAX_PATH, L'x'), data));
    info.attributes = FILE_ATTRIBUTE_REPARSE_POINT;
    CHECK(!convert(info, L"junction", data));
    Metadata copy{};
    CHECK(!metadata(std::as_bytes(std::span(&info, 1)), copy));
    CHECK(!sessionAllowed(2, 1) && !sessionAllowed(2, 0) && sessionAllowed(2, 2));
    CHECK(sessionAllowed(1, 1) && sessionAllowed(1, 2) && !sessionAllowed(0, 2));
    std::puts("PASS directory accepts one extra separator before * or *.* and rejects invalid segments");
    std::puts("PASS exact CWD, Bulk.audit / FastFind.fast rejected");
    std::puts("PASS modes, Win32 arguments, ASCII, link targets, reparse and 8.3");
}

void consumers() {
    Runtime r;
    auto base = GetModuleHandleW(L"kernelbase.dll");
    auto legacy = GetModuleHandleW(L"kernel32.dll");
    CHECK(base && legacy && base != legacy);
    CHECK(!r.recordConsumer(base, NextW, true) && !r.recordConsumer(base, Close, true));
    r.realFindNextFileW = reinterpret_cast<void*>(&FindNextFileW);
    r.realFindClose = reinterpret_cast<void*>(&FindClose);
    CHECK(!r.recordConsumer(nullptr, NextW, true));
    CHECK(!r.recordConsumer(legacy, NextW, true) && !r.recordConsumer(legacy, Close, true));
    r.begin(2);
    CHECK(!r.ready && !(r.hooks & Consumers));
    CHECK(r.recordConsumer(base, NextW, true) && !r.recordConsumer(base, Close, false));
    r.begin(2);
    CHECK(!r.ready && r.hooks == NextW);
    CHECK(r.stop());
    for (unsigned mode : {0u, 1u, 2u}) {
        Runtime unused;
        unused.mode = mode;
        unused.hooks = Consumers;
        const bool keep = unused.stop();
        CHECK(Registry::retain(keep, "FindNextFileW") && Registry::retain(keep, "FindClose"));
        CHECK(!Registry::retain(keep, "FindFirstFileExW"));
    }
    std::puts("PASS retained consumers with partial install and zero issuances in modes 0/1/2");
    std::puts("PASS KernelBase-only gate rejects null detours, Kernel32 fallback and partial install");
}

void arena() {
    Runtime r;
    Wide out{};
    Rows list{row(L"first"), row(L"second")};
    for (unsigned hooks : {0u, unsigned(NextW), unsigned(Close)}) {
        r.registry.install(hooks);
        CHECK(!r.registry.first(list, &out));
    }
    Registry disconnected;
    CHECK(!disconnected.stop() && !disconnected.install(Consumers));
    CHECK(r.registry.install(Consumers));
    CHECK(!r.registry.first(list, static_cast<Wide*>(nullptr)));
    Rows empty;
    const auto missing = r.registry.first(empty, &out);
    CHECK(missing == INVALID_HANDLE_VALUE && GetLastError() == ERROR_FILE_NOT_FOUND);
    auto* bad = static_cast<Wide*>(VirtualAlloc(nullptr, 4096, MEM_RESERVE | MEM_COMMIT, PAGE_NOACCESS));
    CHECK(bad);
    const auto fault = r.registry.first(list, bad);
    CHECK(fault == INVALID_HANDLE_VALUE && GetLastError() == ERROR_NOACCESS);
    CHECK(!r.registry.live() && list.size() == 2);
    SetLastError(sentinel);
    const HANDLE h = r.registry.first(list, &out).value();
    CHECK(GetLastError() == sentinel && sameFields(row(L"first"), out));
    MEMORY_BASIC_INFORMATION memory{};
    CHECK(VirtualQuery(h, &memory, sizeof(memory)) == sizeof(memory));
    CHECK(memory.AllocationBase == h && memory.Type == MEM_PRIVATE && memory.State == MEM_COMMIT);
    auto* base = static_cast<std::byte*>(h);
    CHECK(r.registry.isArenaPointer(base + memory.RegionSize - 1));
    CHECK(!r.registry.isArenaPointer(base + memory.RegionSize));
    CHECK(!r.registry.isArenaPointer(&out) && !r.registry.isArenaPointer(nullptr));
    CHECK(!r.registry.isArenaPointer(INVALID_HANDLE_VALUE));
    int forwarded{};
    auto real = [&] { ++forwarded; return TRUE; };
    CHECK(!r.next(base + 1, &out, real) && GetLastError() == ERROR_INVALID_HANDLE);
    CHECK(!r.close(base + memory.RegionSize - 1, real) && GetLastError() == ERROR_INVALID_HANDLE);
    CHECK(!r.next(h, bad, real) && GetLastError() == ERROR_NOACCESS);
    CHECK(VirtualFree(bad, 0, MEM_RELEASE));
    CHECK(r.registry.live() == 1);
    const bool keep = r.registry.stop();
    CHECK(!r.registry.install(Consumers));
    CHECK(Registry::retain(keep, "FindNextFileW") && Registry::retain(keep, "FindClose"));
    CHECK(!Registry::retain(keep, "FindFirstFileW") && !Registry::retain(false, "FindClose"));
    CHECK(!r.registry.first(empty, &out));
    r.stats.disabled = true;
    SetLastError(sentinel);
    CHECK(r.next(h, &out, real) && GetLastError() == sentinel);
    CHECK(sameFields(row(L"second"), out));
    CHECK(!r.next(h, &out, real) && GetLastError() == ERROR_NO_MORE_FILES);
    SetLastError(sentinel);
    CHECK(r.close(h, real) && GetLastError() == sentinel);
    CHECK(!r.close(h, real) && GetLastError() == ERROR_INVALID_HANDLE);
    CHECK(!r.next(h, &out, real) && GetLastError() == ERROR_INVALID_HANDLE);
    CHECK(!r.registry.live() && !forwarded);
    CHECK(r.next(INVALID_HANDLE_VALUE, &out, real) && r.close(&out, real) && forwarded == 2);
    std::puts("PASS VirtualAlloc, install/remove gates, SEH rollback, LastError, stale handles");
}

void exhaustion() {
    Runtime r;
    r.mode = 2;
    r.ready = r.registry.install(Consumers);
    Wide out{};
    const auto entry = row(L"occupied");
    std::vector<HANDLE> held;
    for (;;) {
        Rows list{entry};
        auto h = r.registry.first(list, &out);
        if (!h) break;
        CHECK(r.registry.isArenaPointer(*h));
        held.push_back(*h);
    }
    CHECK(!held.empty() && held.size() == r.registry.live());
    const auto full = [&] {
        Attempt request{r};
        CHECK(!request.first(true, L"X:\\Data\\meshes\\*", FindExInfoBasic, &out, FindExSearchNameMatch,
                             nullptr, 0, [&](auto&, auto&, Rows& rows) {
                                 rows.push_back(entry);
                                 return Miss::None;
                             }));
    };
    full();
    // Hold every other slot so the free list can return only this one.
    std::array<HANDLE, 16> retired{};
    retired[0] = held.back();
    held.pop_back();
    for (size_t i = 0; i < retired.size(); ++i) {
        if (i) {
            Rows list{entry};
            retired[i] = r.registry.first(list, &out).value();
            CHECK(uintptr_t(retired[i]) == uintptr_t(retired[0]) + i * alignof(void*));
            CHECK(!r.registry.next(retired[i - 1], &out) && GetLastError() == ERROR_INVALID_HANDLE);
        }
        CHECK(r.registry.close(retired[i]));
    }
    full();
    CHECK(r.stats.misses[size_t(Miss::Arena)] == 2);
    for (auto h : retired) CHECK(!r.registry.close(h) && GetLastError() == ERROR_INVALID_HANDLE);
    for (auto h : held) CHECK(r.registry.close(h));
    CHECK(!r.registry.live());
    std::printf("PASS slots=%zu, generation 16 retired, Miss::Arena=2\n", held.size() + 1);
}

void concurrent() {
    Runtime r;
    r.registry.install(Consumers);
    constexpr unsigned rounds = 40000;
    std::barrier sync(5);
    std::atomic_uint forwarded{}, closed{}, reads{};
    HANDLE h{}, stale{};
    auto real = [&] { ++forwarded; return FALSE; };
    auto worker = [&](bool closing) {
        Wide out{};
        for (unsigned i = 0; i < rounds; ++i) {
            sync.arrive_and_wait();
            if (closing) {
                if (r.close(h, real)) ++closed;
                else CHECK(GetLastError() == ERROR_INVALID_HANDLE);
            } else {
                for (unsigned n = 0; n < 6; ++n) {
                    if (r.next(h, &out, real)) {
                        CHECK(out.nFileSizeLow == i);
                        ++reads;
                    } else {
                        const auto e = GetLastError();
                        CHECK(e == ERROR_NO_MORE_FILES || e == ERROR_INVALID_HANDLE);
                        break;
                    }
                }
            }
            sync.arrive_and_wait();
        }
    };
    std::thread a(worker, false), b(worker, false), c(worker, true), d(worker, true);
    Wide out{};
    for (unsigned i = 0; i < rounds; ++i) {
        Rows list(5);
        for (auto& item : list) item.nFileSizeLow = i;
        h = r.registry.first(list, &out).value();
        CHECK(h != INVALID_HANDLE_VALUE);
        if (!i) stale = h;
        else CHECK(!r.close(stale, real) && GetLastError() == ERROR_INVALID_HANDLE);
        sync.arrive_and_wait();
        sync.arrive_and_wait();
        CHECK(!r.registry.live() && closed == i + 1);
        CHECK(!r.next(h, &out, real) && GetLastError() == ERROR_INVALID_HANDLE);
    }
    a.join();
    b.join();
    c.join();
    d.join();
    CHECK(!forwarded && reads > 0);
    std::printf("PASS same handle 2 Next + 2 Close, rounds=%u reads=%u closes=%u forwarded=%u\n",
                rounds, reads.load(), closed.load(), forwarded.load());
}

void compare() {
    Rows list{row(L"alpha"), row(L"beta")};
    auto actual = list[0];
    actual.dwReserved0 = actual.dwReserved1 = 7;
    actual.cFileName[6] = L'x';
    actual.cAlternateFileName[1] = L'y';
    actual.ftLastAccessTime.dwHighDateTime++;
    CHECK(sameFields(list[0], actual));
    Runtime r;
    const HANDLE h = &r;
    r.audit.first(Rows(list), h, &actual, 0);
    auto observe = [&](Runtime& instance, BOOL ok, Wide* data, DWORD expectedError) {
        CHECK(instance.next(h, data, [=] { SetLastError(expectedError); return ok; }) == ok);
        CHECK(GetLastError() == expectedError);
    };
    observe(r, TRUE, &list[1], 0);
    observe(r, FALSE, nullptr, ERROR_NO_MORE_FILES);
    CHECK(r.close(h, [] { return TRUE; }) && !r.stats.pending);
    CHECK(r.stats.checked == 4 && r.stats.access == 1 && !r.stats.different && !r.stats.disabled);
    r.audit.first({}, INVALID_HANDLE_VALUE, &actual, ERROR_FILE_NOT_FOUND);
    CHECK(!r.stats.different);
    auto bad = [&](auto change) {
        Runtime trial;
        auto data = list[0];
        change(data);
        trial.audit.first(Rows(list), h, &data, 0);
        CHECK(trial.stats.disabled && trial.stats.different == 1);
        trial.mode = 1;
        trial.ready = true;
        Attempt attempt{trial};
        bool entered{};
        CHECK(!attempt.first(true, L"data\\textures\\*", FindExInfoStandard, &data,
            FindExSearchNameMatch, nullptr, 0, [&](auto&, auto&, Rows&) { entered = true; return Miss::Cache; }));
        CHECK(!entered && !attempt.expected);
    };
    bad([](Wide& v) { ++v.dwFileAttributes; });
    bad([](Wide& v) { ++v.ftCreationTime.dwLowDateTime; });
    bad([](Wide& v) { ++v.ftLastWriteTime.dwHighDateTime; });
    bad([](Wide& v) { ++v.nFileSizeLow; });
    bad([](Wide& v) { ++v.nFileSizeHigh; });
    bad([](Wide& v) { v.cFileName[1] = L'X'; });
    bad([](Wide& v) { v.cAlternateFileName[0] = L'X'; });
    bad([&](Wide& v) { v = list[1]; });
    for (int variant = 0; variant < 5; ++variant) {
        Runtime trial;
        trial.audit.first(Rows(list), h, &list[0], 0);
        if (variant == 0) observe(trial, FALSE, nullptr, ERROR_NO_MORE_FILES);
        else if (variant == 1) observe(trial, TRUE, &list[0], 0);
        else {
            observe(trial, TRUE, &list[1], 0);
            if (variant == 2) observe(trial, FALSE, nullptr, ERROR_ACCESS_DENIED);
            if (variant == 3) observe(trial, TRUE, &list[1], 0);
            if (variant == 4) {
                CHECK(!trial.close(h, [] { return FALSE; }));
                CHECK(!trial.stats.pending && trial.stats.partial == 1);
            }
        }
        CHECK(trial.stats.disabled && trial.stats.different == 1);
    }
    std::puts("PASS audit field, count, order, EOF, Close, access time, padding and fail-closed");
}

void concurrentAudit() {
    Runtime r;
    const HANDLE h = &r;
    constexpr unsigned workers = 4, calls = 3000;
    Wide first = row(L"first");
    r.audit.first(Rows{first}, h, &first, 0);
    std::atomic_uint forwarded{};
    std::barrier start(workers);
    std::array<std::thread, workers> threads;
    for (auto& worker : threads) {
        worker = std::thread([&] {
            start.arrive_and_wait();
            Wide output{};
            for (unsigned i = 0; i < calls; ++i) {
                SetLastError(sentinel);
                CHECK(r.next(h, &output, [&] {
                    CHECK(GetLastError() == sentinel);
                    ++forwarded;
                    if (i % 8 == 0) std::this_thread::yield();
                    SetLastError(ERROR_SUCCESS);
                    return TRUE;
                }));
                CHECK(GetLastError() == ERROR_SUCCESS);
            }
        });
    }
    for (auto& worker : threads) worker.join();
    CHECK(forwarded == workers * calls && !r.stats.different && !r.stats.disabled);
    CHECK(!r.audit.find(h) && !r.stats.pending && r.stats.raced == 1 && r.stats.checked == 1);
    CHECK(r.stats.summary(1, Consumers, true).find(" raced=1 ") != std::string::npos);
    CHECK(r.close(h, [] { SetLastError(sentinel); return TRUE; }) && GetLastError() == sentinel);
    std::printf("PASS passive audit Next=%u raced=1 different=0 pending=0\n", forwarded.load());

    // The owner is inside real Next. A nested or foreign call must finish
    // before the owner's callback returns, even on the same handle.
    for (bool foreign : {false, true}) {
        for (bool closing : {false, true}) {
            Runtime trial;
            Wide out{};
            trial.audit.first(Rows{first}, h, &first, 0);
            const auto cursor = trial.audit.find(h);
            static std::atomic_uint drains{};
            drains = 0;
            trial.stats.finish([](const Stats& stats) noexcept {
                CHECK(stats.raced == 1 && !stats.pending);
                ++drains;
                SetLastError(ERROR_ACCESS_DENIED);
            });
            unsigned nestedCalls{};
            auto overlap = [&] {
                Wide data{};
                auto real = [&] {
                    CHECK(GetLastError() == sentinel);
                    ++nestedCalls;
                    SetLastError(ERROR_SUCCESS);
                    return TRUE;
                };
                SetLastError(sentinel);
                CHECK(closing ? trial.close(h, real) : trial.next(h, &data, real));
                CHECK(GetLastError() == ERROR_SUCCESS);
            };
            SetLastError(sentinel);
            CHECK(!trial.next(h, &out, [&] {
                CHECK(GetLastError() == sentinel);
                if (foreign) std::thread(overlap).join();
                else overlap();
                CHECK(nestedCalls == 1 && drains == 1 && cursor->dropped && !cursor->counted);
                SetLastError(ERROR_READ_FAULT);
                return FALSE;
            }));
            CHECK(GetLastError() == ERROR_READ_FAULT);
            if (!closing) CHECK(trial.close(h, [] { return TRUE; }));
            CHECK(!trial.audit.find(h) && !trial.stats.pending && trial.stats.raced == 1);
            CHECK(!trial.stats.different && !trial.stats.disabled && trial.stats.checked == 1);
        }
    }
    std::puts("PASS owner reentry and foreign Next/Next + Next/Close, raced=1 each, native results preserved");
}

void ownerNextDuringClose() {
    Runtime trial;
    const HANDLE h = &trial;
    Wide first = row(L"first"), out{};
    trial.audit.first(Rows{first}, h, &first, 0);
    std::barrier step(2);
    std::thread closer([&] {
        step.arrive_and_wait(); // The owner is inside native Next.
        SetLastError(sentinel);
        CHECK(trial.close(h, [&] {
            CHECK(GetLastError() == sentinel);
            step.arrive_and_wait(); // Native Close has invalidated h.
            step.arrive_and_wait(); // Hold its return until Next finishes.
            SetLastError(ERROR_SUCCESS);
            return TRUE;
        }));
        CHECK(GetLastError() == ERROR_SUCCESS);
    });
    SetLastError(sentinel);
    CHECK(!trial.next(h, &out, [&] {
        CHECK(GetLastError() == sentinel);
        step.arrive_and_wait();
        step.arrive_and_wait();
        SetLastError(ERROR_INVALID_HANDLE);
        return FALSE;
    }));
    CHECK(GetLastError() == ERROR_INVALID_HANDLE);
    CHECK(trial.stats.different == 0 && !trial.stats.disabled);
    CHECK(trial.stats.raced == 1 && trial.stats.pending == 0);
    step.arrive_and_wait();
    closer.join();
    CHECK(trial.stats.raced == 1 && !trial.stats.pending && !trial.stats.different && !trial.stats.disabled);
    std::puts("PASS owner Next during native Close: ERROR_INVALID_HANDLE preserved, raced=1 different=0 pending=0");
}

void insideNativeClose() {
    Runtime r;
    const HANDLE h = &r;
    Wide first = row(L"first"), second = row(L"second"), output{};
    const auto eof = [] { SetLastError(ERROR_NO_MORE_FILES); return FALSE; };
    r.audit.first(Rows{first}, h, &first, 0);
    CHECK(!r.next(h, &output, eof));
    std::atomic_uint forwarded{};
    SetLastError(sentinel);
    CHECK(r.close(h, [&] {
        CHECK(GetLastError() == sentinel);
        CHECK(!r.audit.find(h) && r.stats.pending == 1);
        // ANSI conversion failure can call Close before any First returns.
        SetLastError(ERROR_NO_UNICODE_TRANSLATION);
        CHECK(r.close(h, [&] {
            CHECK(GetLastError() == ERROR_NO_UNICODE_TRANSLATION);
            ++forwarded;
            return TRUE;
        }));
        CHECK(GetLastError() == ERROR_NO_UNICODE_TRANSLATION);

        // A search that bypassed every First hook can reuse the same value.
        std::thread nextB([&] {
            Wide data{};
            CHECK(r.next(h, &data, [&] { ++forwarded; SetLastError(sentinel); return TRUE; }));
            CHECK(GetLastError() == sentinel);
        });
        std::thread duplicate([&] {
            CHECK(r.close(h, [&] { ++forwarded; SetLastError(sentinel); return TRUE; }));
            CHECK(GetLastError() == sentinel);
        });
        nextB.join();
        duplicate.join();
        CHECK(forwarded == 3 && r.stats.pending == 1);
        SetLastError(sentinel);
        return TRUE;
    }));
    CHECK(GetLastError() == sentinel);
    CHECK(!r.stats.raced && !r.stats.pending && !r.stats.different && !r.audit.find(h));
    std::puts("PASS native Close reuse: ANSI cleanup and unhooked Next/Close forwarded=3 invalid=0 raced=0 pending=0");

    r.audit.first(Rows{first}, h, &first, 0);
    CHECK(!r.next(h, &output, eof));
    const auto closing = r.audit.find(h);
    CHECK(r.close(h, [&] {
        CHECK(!r.audit.find(h) && r.stats.pending == 1);
        r.audit.first(Rows{first, second}, h, &first, 0);
        CHECK(r.stats.pending == 2 && r.audit.find(h) != closing);
        return TRUE;
    }));
    CHECK(r.stats.pending == 1 && r.audit.find(h) && r.audit.find(h) != closing);
    CHECK(r.next(h, &output, [&] { output = second; return TRUE; }));
    CHECK(!r.next(h, &output, eof) && r.close(h, [] { return TRUE; }));
    CHECK(!r.stats.disabled && !r.stats.pending && !r.stats.partial && !r.stats.different);
    CHECK(r.stats.checked == 10);
    std::puts("PASS handle reuse inside native Close: successor audited to EOF, pending=0 partial=0");
}

void unauditedReuse() {
    enum class Case { OwnerOff, CacheMiss, Disabled, Mismatch, Inactive };
    for (const auto scenario : {Case::OwnerOff, Case::CacheMiss, Case::Disabled,
                                Case::Mismatch, Case::Inactive}) {
        Runtime r;
        r.mode = 1;
        r.ready = true;
        const HANDLE h = &r;
        Wide initial = row(L"initial"), fresh = row(L"fresh"), out{};
        r.audit.first(Rows{initial}, h, &initial, 0);
        CHECK(!r.next(h, &out, [] { SetLastError(ERROR_NO_MORE_FILES); return FALSE; }));
        unsigned nativeNext{}, nativeClose{};
        CHECK(r.close(h, [&] {
            CHECK(!r.audit.find(h) && r.stats.pending == 1);
            SetLastError(sentinel);
            if (scenario == Case::Disabled || scenario == Case::Mismatch) {
                r.stats.disabled = scenario == Case::Disabled;
                r.audit.first(Rows{initial}, h, &fresh, sentinel);
            } else if (scenario != Case::Inactive) {
                Attempt first{r};
                CHECK(!first.first(scenario != Case::OwnerOff, L"Data\\meshes\\*",
                    FindExInfoStandard, &fresh, FindExSearchNameMatch, nullptr, 0,
                    [](auto&, auto&, Rows&) { return Miss::Cache; }));
                CHECK(!first.expected);
                first.observe(h, &fresh, sentinel);
            }
            CHECK(GetLastError() == sentinel);
            CHECK(!r.audit.find(h) && r.stats.pending == 1);
            CHECK(r.next(h, &out, [&] { ++nativeNext; out = fresh; SetLastError(sentinel); return TRUE; }));
            CHECK(GetLastError() == sentinel && sameFields(out, fresh));
            CHECK(r.close(h, [&] { ++nativeClose; SetLastError(sentinel); return TRUE; }));
            CHECK(GetLastError() == sentinel && r.stats.pending == 1);
            return TRUE;
        }));
        CHECK(nativeNext == 1 && nativeClose == 1 && !r.stats.pending && !r.audit.find(h));
        CHECK(r.stats.different == (scenario == Case::Mismatch ? 1u : 0u));
        CHECK(!r.stats.partial && !r.stats.raced && !r.registry.live());
    }
    std::puts("PASS unaudited reuse owner-off/miss/disabled/mismatch/inactive, native Next=5 Close=5 invalid=0 pending=0");
}

void onceAtStartup() {
    static std::atomic_uint reads{};
    const auto read = []() noexcept {
        ++reads;
        SetLastError(ERROR_FILE_NOT_FOUND);
        return 2u;
    };
    Runtime sequential;
    sequential.beginOnce(read);
    sequential.beginOnce(read);
    CHECK(reads == 1 && sequential.mode == 2);
    Runtime concurrentStart;
    constexpr unsigned workers = 8;
    std::barrier start(workers);
    std::array<std::thread, workers> threads;
    for (auto& worker : threads) {
        worker = std::thread([&] {
            start.arrive_and_wait();
            SetLastError(sentinel);
            concurrentStart.beginOnce(read);
            CHECK(GetLastError() == sentinel && concurrentStart.mode == 2);
        });
    }
    for (auto& worker : threads) worker.join();
    concurrentStart.beginOnce();
    CHECK(reads == 2 && concurrentStart.mode == 2);
    std::puts("PASS beginOnce: sequential calls=2 and concurrent callers=8, initializations=1 per runtime");
}

void lateAudit() {
    Runtime r;
    Rows records{row(L"one"), row(L"two")};
    const HANDLE h = &r, other = &records;
    r.audit.first(Rows(records), h, &records.front(), 0);
    r.audit.first(Rows(records), other, &records.front(), 0);
    static unsigned callbacks{};
    r.stats.finish([](const Stats& stats) noexcept {
        CHECK(stats.different == 1);
        CHECK(stats.pending == (callbacks == 0 ? 2u : 0u));
        ++callbacks;
        SetLastError(ERROR_ACCESS_DENIED);
    });
    CHECK(r.stats.finished && !callbacks);
    CHECK(r.stats.summary(1, Consumers, true).find(" pending=2 ") != std::string::npos);
    auto different = row(L"changed");
    CHECK(r.next(h, &different, [] { SetLastError(sentinel); return TRUE; }));
    CHECK(GetLastError() == sentinel && callbacks == 1 && r.stats.disabled);
    CHECK(r.close(h, [] { return TRUE; }) && callbacks == 1);
    CHECK(r.close(other, [] { SetLastError(sentinel); return TRUE; }));
    CHECK(GetLastError() == sentinel && callbacks == 2 && r.stats.pending == 0);
    Runtime clean;
    clean.audit.first(Rows(records), h, &records.front(), 0);
    clean.stats.finish([](const Stats& stats) noexcept {
        CHECK(stats.pending == 0 && !stats.different && stats.partial == 1);
        ++callbacks;
    });
    CHECK(clean.close(h, [] { return TRUE; }) && callbacks == 3 && !clean.stats.disabled);
    Runtime denied;
    denied.audit.first(Rows(records), INVALID_HANDLE_VALUE, &records.front(), ERROR_SHARING_VIOLATION);
    CHECK(denied.stats.disabled && denied.stats.openDifferent == 1 && denied.stats.different == 1);
    std::puts("PASS finish pending=2, late mismatch and final drain callbacks, clean drain, open mismatch");
}

struct TempDirectory {
    // The test runs from its private build directory.
    std::string name = "FastFind-" + std::to_string(GetCurrentProcessId()) + "-" +
                       std::to_string(GetTickCount64());
    std::wstring wide{name.begin(), name.end()};
    std::vector<std::wstring> made;

    TempDirectory() {
        CHECK(CreateDirectoryW(wide.c_str(), nullptr));
        add(L"one");
        add(L"two.txt");
        add(L"zzz");
    }
    void add(const wchar_t* leaf) {
        made.push_back(wide + L"\\" + leaf);
        HANDLE file = CreateFileW(made.back().c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW,
                                  FILE_ATTRIBUTE_NORMAL, nullptr);
        CHECK(file != INVALID_HANDLE_VALUE);
        DWORD bytes{};
        CHECK(WriteFile(file, "test", 4, &bytes, nullptr) && bytes == 4);
        CHECK(CloseHandle(file));
    }
    ~TempDirectory() {
        for (auto& file : made) CHECK(DeleteFileW(file.c_str()));
        CHECK(RemoveDirectoryW(wide.c_str()));
    }
};

struct Record {
    const FILE_ID_BOTH_DIR_INFO* p;
    size_t remaining;
    bool isTruncated() const {
        return remaining < offsetof(FILE_ID_BOTH_DIR_INFO, FileName) + size_t(p->FileNameLength);
    }
    std::wstring_view fileNameView() const { return {p->FileName, p->FileNameLength / sizeof(wchar_t)}; }
    std::wstring fileName() const { return std::wstring(fileNameView()); }
    std::span<const std::byte> bytes() const {
        return {reinterpret_cast<const std::byte*>(p), offsetof(FILE_ID_BOTH_DIR_INFO, FileName) +
                                                      size_t(p->FileNameLength)};
    }
};

struct Reader {
    const FILE_ID_BOTH_DIR_INFO* cursor;
    size_t remaining;
    std::optional<Record> next() {
        if (!cursor) return {};
        CHECK(remaining >= offsetof(FILE_ID_BOTH_DIR_INFO, FileName));
        Record result{cursor, remaining};
        CHECK(cursor->NextEntryOffset <= remaining);
        remaining -= cursor->NextEntryOffset;
        cursor = cursor->NextEntryOffset ? reinterpret_cast<const FILE_ID_BOTH_DIR_INFO*>(
            reinterpret_cast<const std::byte*>(cursor) + cursor->NextEntryOffset) : nullptr;
        return result;
    }
};

void background(const TempDirectory& folder) {
    enum class Class { FileFullDirectoryInformation, FileBothDirectoryInformation };
    constexpr auto both = Class::FileBothDirectoryInformation;
    constexpr auto full = Class::FileFullDirectoryInformation;
    Runtime inactive;
    inactive.begin(2); // No consumers installed.
    CHECK(inactive.mode == 2 && !inactive.ready && !inactive.activeMode());
    const auto disabledOrder = buildOrder<Class>(0, inactive.activeMode());
    CHECK(disabledOrder[0] == full && disabledOrder[1] == both);
    CHECK(!wantDots(both, 0, inactive.activeMode()) && !wantDots(full, 0, inactive.activeMode()));
    std::puts("PASS failed begin mode=2 ready=0 activeMode=0 order=Full,Both wantDots=0");
    for (auto mode : {0u, 1u, 2u}) {
        for (auto deadline : {0ull, 1ull}) {
            const bool activeMain = !deadline && mode;
            const auto order = buildOrder<Class>(deadline, mode);
            CHECK(order[0] == (activeMain ? both : full) && order[1] == (activeMain ? full : both));
            CHECK(wantDots(both, deadline, mode) == activeMain && !wantDots(full, deadline, mode));
        }
    }
    CHECK(Dots::queryOne(false, 1) && !Dots::queryOne(true, 1) && !Dots::queryOne(true, 2));
    HANDLE dir = CreateFileW(folder.wide.c_str(), FILE_LIST_DIRECTORY | SYNCHRONIZE,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING,
        FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    CHECK(dir != INVALID_HANDLE_VALUE);
    alignas(8) std::byte buffer[8192]{};
    CHECK(GetFileInformationByHandleEx(dir, FileIdBothDirectoryInfo, buffer, sizeof(buffer)));
    CHECK(CloseHandle(dir));
    auto* first = reinterpret_cast<const FILE_ID_BOTH_DIR_INFO*>(buffer);
    for (size_t count : {1u, 2u}) {
        Reader reader{first, sizeof(buffer)};
        std::unordered_set<std::wstring> names{L"one"};
        if (count == 2) names.insert(L"two.txt");
        std::unordered_map<std::wstring, Metadata> places;
        Dots dots;
        CHECK(dots.scan(reader, names, places, [&](auto name, Record record) {
            CHECK(metadata(record.bytes(), places[name]));
        }));
        CHECK(reader.next().value().fileNameView() == (count == 1 ? L"two.txt" : L"zzz"));
        CHECK(dots.complete() && names.size() == places.size());
        CHECK(!places.contains(L".") && !places.contains(L".."));
        Rows data;
        CHECK(dots.append(data) && data.size() == 2);
        CHECK(std::wstring_view(data[0].cFileName) == L"." && std::wstring_view(data[1].cFileName) == L"..");
        CHECK(!data[0].cAlternateFileName[0] && !data[1].cAlternateFileName[0]);
        CHECK(convert(places.at(L"one"), L"virtual", data.emplace_back()));
        CHECK(data.back().nFileSizeLow == 4 && !data.back().cAlternateFileName[0]);
    }
    std::puts("PASS Dots single/multi and early stop, Warm order and wantDots for Early, off, audit and fast");
}

Rows readWide(const std::wstring& pattern) {
    Wide data{};
    std::memset(&data, 0xCC, sizeof(data));
    HANDLE h = FindFirstFileW(pattern.c_str(), &data);
    CHECK(h != INVALID_HANDLE_VALUE);
    Rows rows;
    do {
        rows.push_back(data);
        std::memset(&data, 0xCC, sizeof(data));
    } while (FindNextFileW(h, &data));
    CHECK(GetLastError() == ERROR_NO_MORE_FILES && FindClose(h));
    return rows;
}

std::vector<std::string> readAnsi(const std::string& pattern) {
    Ansi data{};
    std::memset(&data, 0xCC, sizeof(data));
    HANDLE h = FindFirstFileA(pattern.c_str(), &data);
    CHECK(h != INVALID_HANDLE_VALUE);
    std::vector<std::string> names;
    do {
        names.emplace_back(data.cFileName);
        std::memset(&data, 0xCC, sizeof(data));
    } while (FindNextFileA(h, &data));
    CHECK(GetLastError() == ERROR_NO_MORE_FILES && FindClose(h));
    return names;
}

void host(const TempDirectory& folder) {
    const auto pattern = folder.wide + L"\\*";
    const auto ansi = folder.name + "\\*.*";
    const auto rows = readWide(pattern);
    const auto names = readAnsi(ansi);
    CHECK(rows.size() == 5 && names.size() == rows.size());
    Runtime r;
    r.hooks = Consumers;
    r.begin(2);
    CHECK(!r.ansiReady && !r.ready); // no consumer hooks in the standalone executable
    r.registry.install(Consumers);
    r.ready = true;
    auto build = [&](auto&, const auto& cwd, Rows& data) {
        CHECK(!cwd.empty());
        data = rows;
        SetLastError(ERROR_INVALID_DATA);
        return Miss::None;
    };
    Wide w{};
    Ansi a{};
    Attempt search{r};
    CHECK(!search.first(false, pattern.c_str(), FindExInfoStandard, &w, FindExSearchNameMatch, nullptr, 0, build));
    CHECK(!search.first(true, ansi.c_str(), FindExInfoBasic, &a, FindExSearchNameMatch, nullptr, 0, build));
    CHECK(!search.first(true, pattern.c_str(), FindExInfoBasic, static_cast<Wide*>(nullptr),
                        FindExSearchNameMatch, nullptr, 0, build));
    r.ansiReady = true;
    SetLastError(sentinel);
    auto synthetic = search.first(true, ansi.c_str(), FindExInfoBasic, &a, FindExSearchNameMatch,
                                  nullptr, FIND_FIRST_EX_LARGE_FETCH, build);
    CHECK(GetLastError() == sentinel && synthetic && r.registry.isArenaPointer(*synthetic));
    CHECK(names.front() == a.cFileName && !a.cAlternateFileName[0]);
    for (size_t i = 1; i < rows.size(); ++i)
        CHECK(r.registry.next(*synthetic, &w) && sameFields(rows[i], w));
    CHECK(!r.registry.next(*synthetic, &w) && GetLastError() == ERROR_NO_MORE_FILES);
    CHECK(r.registry.close(*synthetic));
    r.mode = 1;
    CHECK(!search.first(true, pattern.c_str(), FindExInfoStandard, &w,
                        FindExSearchNameMatch, nullptr, 0, build));
    HANDLE h = FindFirstFileW(pattern.c_str(), &w);
    CHECK(h != INVALID_HANDLE_VALUE && !r.registry.isArenaPointer(h));
    search.observe(h, &w, GetLastError());
    while (r.next(h, &w, [&] { return FindNextFileW(h, &w); })) {}
    CHECK(GetLastError() == ERROR_NO_MORE_FILES);
    CHECK(r.close(h, [&] { return FindClose(h); }));
    CHECK(!r.stats.different && r.stats.checked == rows.size() + 2);
    std::puts("PASS real temporary directory W/A enumeration, probe gate, synthetic rows and native audit");
}

void nonAscii(TempDirectory& folder) {
    folder.add(L"\u03a9-file");
    const auto pattern = folder.wide + L"\\*";
    const auto ansi = folder.name + "\\*";
    auto rows = readWide(pattern);
    CHECK(std::any_of(rows.begin(), rows.end(), [](const auto& v) { return !ascii(v.cFileName); }));
    Runtime r;
    r.registry.install(Consumers);
    r.mode = 2;
    r.ansiReady = r.ready = true;
    Attempt request{r};
    Ansi a{};
    Wide w{};
    auto build = [&](auto&, auto&, Rows& dst) { dst = rows; return Miss::None; };
    CHECK(!request.first(true, ansi.c_str(), FindExInfoStandard, &a, FindExSearchNameMatch, nullptr, 0, build));
    CHECK(r.stats.misses[size_t(Miss::Ansi)] == 1 && !r.registry.live());
    CHECK(readAnsi(ansi).size() == rows.size());
    auto h = request.first(true, pattern.c_str(), FindExInfoStandard, &w, FindExSearchNameMatch, nullptr, 0, build);
    CHECK(h && r.registry.isArenaPointer(*h));
    CHECK(r.registry.close(*h));
    bool entered{};
    CHECK(!request.first(true, "data\\\x80\\*", FindExInfoStandard, &a, FindExSearchNameMatch,
                         nullptr, 0, [&](auto&, auto&, Rows&) { entered = true; return Miss::Cache; }));
    CHECK(!entered && !r.registry.live());
    std::puts("PASS ANSI non-ASCII path and later entry fallback, Unicode W");
}

#ifdef FASTFIND_HOST_HOOKS
Rows snapshot;
bool active{};
HANDLE outer{}, nested{};
unsigned nestedCalls{}, forwarded{};

template<class Char, class Data, class Original>
HANDLE first(const Char* path, FINDEX_INFO_LEVELS level, Data* data, FINDEX_SEARCH_OPS op,
             void* filter, DWORD flags, Original original) {
    Attempt request{runtime};
    if (auto h = request.first(active, path, level, data, op, filter, flags,
            [](const auto&, auto&, Rows& rows) { rows = snapshot; return Miss::None; })) return *h;
    HANDLE h = original();
    request.observe(h, data, GetLastError());
    return h;
}

HANDLE WINAPI firstW(LPCWSTR path, Wide* data) {
    return first(path, FindExInfoStandard, data, FindExSearchNameMatch, nullptr, 0,
                 [=] { return FindFirstFileW(path, data); });
}
HANDLE WINAPI firstA(LPCSTR path, Ansi* data) {
    return first(path, FindExInfoStandard, data, FindExSearchNameMatch, nullptr, 0,
                 [=] { return FindFirstFileA(path, data); });
}
HANDLE WINAPI exW(LPCWSTR path, FINDEX_INFO_LEVELS level, void* data, FINDEX_SEARCH_OPS op,
                  void* filter, DWORD flags) {
    return first(path, level, static_cast<Wide*>(data), op, filter, flags,
                 [=] { return FindFirstFileExW(path, level, data, op, filter, flags); });
}
HANDLE WINAPI exA(LPCSTR path, FINDEX_INFO_LEVELS level, void* data, FINDEX_SEARCH_OPS op,
                  void* filter, DWORD flags) {
    return first(path, level, static_cast<Ansi*>(data), op, filter, flags,
                 [=] { return FindFirstFileExA(path, level, data, op, filter, flags); });
}
BOOL WINAPI nextW(HANDLE h, Wide* data) {
    if (outer && h == outer) {
        CHECK(runtime.registry.isArenaPointer(h));
        Wide output{};
        CHECK(FindNextFileW(nested, &output) && sameFields(snapshot.at(1), output));
        ++nestedCalls;
    }
    return runtime.next(h, data, [=] {
        ++forwarded;
        return runtime.originalNext()(h, data);
    });
}
BOOL WINAPI closeFind(HANDLE h) {
    if (outer && h == outer) {
        CHECK(runtime.registry.isArenaPointer(h) && FindClose(nested));
        ++nestedCalls;
    }
    return runtime.close(h, [=] {
        ++forwarded;
        return runtime.originalClose()(h);
    });
}

int WINAPI replacement() { return 42; }

void activeInstall(BYTE* entry, bool direct) {
    using namespace HookLib;
    using Function = int (WINAPI*)();
    CHECK(GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtGetNextThread"));
    // PAUSE lets us sample a natural instruction boundary inside the jump.
    // The regular hook has a two-byte instruction followed by a four-byte one.
    constexpr BYTE consumer[] = {0xf3, 0x90, 0xf3, 0x90, 0x90, 0xb8, 7, 0, 0, 0, 0xc3};
    constexpr BYTE regular[] = {0xf3, 0x90, 0x48, 0x83, 0xec, 0x30, 0x48, 0x83, 0xc4, 0x30,
                                0xb8, 7, 0, 0, 0, 0xc3};
    const auto original = direct ? std::span<const BYTE>(consumer) : std::span<const BYTE>(regular);
    std::memcpy(entry, original.data(), original.size());
    CHECK(FlushInstructionCache(GetCurrentProcess(), entry, original.size()));
    TrampolinePool::instance().setBlock(direct);
    const auto invoke = reinterpret_cast<Function>(entry);
    std::atomic_bool stop{};
    std::atomic_uint native{}, redirected{}, finished{};
    auto run = [&] {
        while (!stop.load()) {
            const int value = invoke();
            if (value == 7) ++native;
            else {
                CHECK(value == 42);
                ++redirected;
            }
        }
    };
    std::thread caller(run), sampled(run);
    const auto handle = sampled.native_handle();
    const auto limit = GetTickCount64() + 10000;
    CONTEXT context{};
    context.ContextFlags = CONTEXT_CONTROL;
    uintptr_t offset{};
    for (;;) {
        CHECK(GetTickCount64() < limit);
        CHECK(SuspendThread(handle) == 0);
        CHECK(GetThreadContext(handle, &context));
        offset = context.Rip - reinterpret_cast<uintptr_t>(entry);
        if (offset == 2 || (direct && offset == 4)) break;
        CHECK(ResumeThread(handle) == 1);
        std::this_thread::yield();
    }
    // Keep one extra suspend count on the sampled thread so we can inspect
    // its relocated PC after installation. The other thread keeps calling.
    const auto before = native.load();
    while (native.load() == before) CHECK(GetTickCount64() < limit);
    std::thread churn([&] {
        while (!stop.load()) {
            std::thread shortLived([&] {
                const int value = invoke();
                CHECK(value == 7 || value == 42);
            });
            shortLived.join();
            ++finished;
        }
    });
    while (!finished.load()) CHECK(GetTickCount64() < limit);
    LPVOID detour{};
    HookError hookError = ERR_NONE;
    const auto redirect = reinterpret_cast<void*>(&replacement);
    const auto id = direct ? InstallDirectHook(entry, redirect, &detour, &hookError)
                           : InstallHook(entry, redirect, &hookError);
    CHECK(id != INVALID_HOOK && hookError == ERR_NONE);
    if (!direct) detour = GetDetour(id);
    CHECK(detour);
    CHECK(GetThreadContext(handle, &context));
    CHECK(context.Rip == reinterpret_cast<uintptr_t>(detour) + offset);
    CHECK(ResumeThread(handle) == 1);
    CHECK(invoke() == 42 && reinterpret_cast<Function>(detour)() == 7);
    while (!redirected.load()) CHECK(GetTickCount64() < limit);
    const auto during = finished.load();
    while (finished.load() == during) CHECK(GetTickCount64() < limit);
    CHECK(RemoveHook(id));
    const auto restored = native.load();
    while (native.load() == restored) CHECK(GetTickCount64() < limit);
    stop = true;
    caller.join();
    sampled.join();
    churn.join();
    TrampolinePool::instance().setBlock(true);
    CHECK(!std::memcmp(entry, original.data(), original.size()) && invoke() == 7);
    std::printf("PASS NtGetNextThread active %s install/remove, RIP +%zu relocated, short-lived=%u redirect=42 restored=7\n",
                direct ? "direct" : "regular", offset, finished.load());
}

void patchRoundTrip() {
    using namespace HookLib;
    using Function = int (WINAPI*)();
    auto* page = static_cast<BYTE*>(VirtualAlloc(nullptr, 4096, MEM_RESERVE | MEM_COMMIT,
                                                PAGE_EXECUTE_READWRITE));
    CHECK(page);
    std::memset(page, 0xcc, 4096);
    auto* entry = page + 64;
    auto* jump = entry + 16;
    auto* slot = entry + 32;
    auto* target = entry + 48;
    const auto redirect = reinterpret_cast<void*>(&replacement);
    const auto invoke = reinterpret_cast<Function>(entry);
    constexpr BYTE original[] = {0xb8, 7, 0, 0, 0, 0xc3, 0xcc, 0xcc}; // return 7
    std::memcpy(target, original, sizeof(original));
    // A short jump to a RIP-relative indirect jump through an aligned slot.
    entry[0] = 0xeb;
    entry[1] = 14;
    constexpr BYTE indirect[] = {0xff, 0x25, 10, 0, 0, 0};
    std::memcpy(jump, indirect, sizeof(indirect));
    std::memcpy(slot, &target, sizeof(target));
    CHECK(FlushInstructionCache(GetCurrentProcess(), entry, 56) && invoke() == 7);
    HookError hookError = ERR_NONE;
    auto id = InstallHook(entry, redirect, &hookError);
    CHECK(id != INVALID_HOOK && hookError == ERR_NONE);
    CHECK(std::string_view(GetHookType(id)) == "rip indirection modified");
    CHECK(GetDetour(id) == target && std::memcmp(slot, &target, sizeof(target)) != 0);
    CHECK(RemoveHook(id));
    CHECK(!std::memcmp(slot, &target, sizeof(target)) && invoke() == 7);
    std::puts("PASS InstallHook RIP indirect slot restored to original target");

    // Same RIP-relative instruction, with its aligned pointer before the jump.
    slot = entry + 8;
    const auto displacement = static_cast<int32_t>(slot - (jump + sizeof(indirect)));
    CHECK(displacement < 0);
    std::memcpy(jump + 2, &displacement, sizeof(displacement));
    std::memcpy(slot, &target, sizeof(target));
    CHECK(FlushInstructionCache(GetCurrentProcess(), entry, 56) && invoke() == 7);
    auto& pool = TrampolinePool::instance();
    for (const bool direct : {false, true}) {
        LPVOID continuation{};
        id = direct ? InstallDirectHook(entry, redirect, &continuation, &hookError)
                    : InstallHook(entry, redirect, &hookError);
        CHECK(id != INVALID_HOOK && hookError == ERR_NONE);
        CHECK(std::string_view(GetHookType(id)) == "rip indirection modified");
        CHECK(GetDetour(id) == target && (!direct || continuation == target));
        CHECK(std::memcmp(slot, &target, sizeof(target)) != 0);
        pool.setBlock(false);
        CHECK(invoke() == 42 && reinterpret_cast<Function>(GetDetour(id))() == 7);
        pool.setBlock(true);
        CHECK(RemoveHook(id));
        CHECK(!std::memcmp(slot, &target, sizeof(target)) && invoke() == 7);
    }
    std::printf("PASS RIP disp32=%d normal/direct redirect=42 detour=7 restored=7\n", displacement);

    // PRE_PATCHUSED with just two bytes at the second jump.
    constexpr BYTE shortChain[] = {0xeb, 30, 0xcc, 0xcc, 0xcc, 0xcc, 0xcc, 0xcc};
    std::memcpy(jump, shortChain, sizeof(shortChain));
    CHECK(FlushInstructionCache(GetCurrentProcess(), jump, sizeof(shortChain)));
    id = InstallHook(entry, redirect, &hookError);
    if (id != INVALID_HOOK || hookError != ERR_FUNCEND)
        std::fprintf(stderr, "short chain: handle=%lu type=%s hookError=%d entry=%02x jump=%02x\n",
                     id, GetHookType(id), static_cast<int>(hookError), entry[0], jump[0]);
    CHECK(id == INVALID_HOOK && hookError == ERR_FUNCEND);
    CHECK(!std::memcmp(jump, shortChain, sizeof(shortChain)) && invoke() == 7);
    // The x64 disassembly window is larger than the actual E9 instruction.
    constexpr BYTE longChain[] = {0xe9, 27, 0, 0, 0, 0xcc, 0xcc, 0xcc};
    std::memcpy(jump, longChain, sizeof(longChain));
    CHECK(FlushInstructionCache(GetCurrentProcess(), jump, sizeof(longChain)));
    id = InstallHook(entry, redirect, &hookError);
    CHECK(id != INVALID_HOOK && hookError == ERR_NONE && GetDetour(id) == target);
    CHECK(std::string_view(GetHookType(id)) == "chained patch" && jump[0] == 0xe9);
    CHECK(RemoveHook(id));
    CHECK(!std::memcmp(jump, longChain, sizeof(longChain)) && invoke() == 7);
    std::puts("PASS PRE_PATCHUSED 2B rejected ERR_FUNCEND, 5B accepted and restored");

    // sub rsp, 28h; call rel32; add rsp, 28h; ret. The call overlaps the five-byte patch.
    constexpr BYTE relative[] = {0x48, 0x83, 0xec, 0x28, 0xe8, 0x2b, 0, 0, 0,
                                 0x48, 0x83, 0xc4, 0x28, 0xc3};
    std::memcpy(entry, relative, sizeof(relative));
    std::memcpy(entry + 9 + 0x2b, original, sizeof(original));
    CHECK(FlushInstructionCache(GetCurrentProcess(), page, 4096) && invoke() == 7);
    hookError = ERR_NONE;
    CHECK(InstallHook(entry, redirect, &hookError) == INVALID_HOOK && hookError == ERR_RIP);
    CHECK(!std::memcmp(entry, relative, sizeof(relative)) && invoke() == 7);
    std::puts("PASS regular InstallHook rejects UD_OP_JIMM call rel32 with ERR_RIP, bytes unchanged");

    // The entry is aligned and the preceding bytes are not hotpatch space.
    std::memcpy(entry, original, sizeof(original));
    CHECK(FlushInstructionCache(GetCurrentProcess(), entry, sizeof(original)));
    LPVOID detour{};
    id = InstallDirectHook(entry, redirect, &detour, &hookError);
    CHECK(id != INVALID_HOOK && hookError == ERR_NONE && detour && GetDetour(id) == detour);
    CHECK(entry[0] == 0xe9 && !std::memcmp(entry + 5, original + 5, 3));
    CHECK(invoke() == 42 && reinterpret_cast<Function>(detour)() == 7);
    CHECK(RemoveHook(id));
    CHECK(!std::memcmp(entry, original, sizeof(original)) && invoke() == 7);
    activeInstall(entry, true);
    activeInstall(entry, false);
    CHECK(VirtualFree(page, 0, MEM_RELEASE));
    std::puts("PASS InstallDirectHook E9 jump and detour, RemoveHook restored 8/8 bytes");
}

unsigned attributeCalls{};

BOOL WINAPI setAttributes(LPCWSTR path, DWORD attributes) {
    ++attributeCalls;
    return SetFileAttributesW(path, attributes);
}

void attributeFallback(const std::wstring& file) {
    using namespace HookLib;
    const auto base = GetModuleHandleW(L"kernelbase.dll");
    const auto legacy = GetModuleHandleW(L"kernel32.dll");
    constexpr auto name = "SetFileAttributesW";
    const auto* entry = reinterpret_cast<const BYTE*>(GetProcAddress(base, name));
    const auto* fallback = reinterpret_cast<const BYTE*>(GetProcAddress(legacy, name));
    CHECK(entry && fallback);
    const auto redirect = reinterpret_cast<void*>(&setAttributes);
    constexpr BYTE prefix[] = {0x48, 0x83, 0xec, 0x28, 0xe8};
    BYTE saved[sizeof(prefix) + sizeof(int32_t)]{};
    HookError hookError = ERR_NONE;
    if (!std::memcmp(entry, prefix, sizeof(prefix))) {
        std::memcpy(saved, entry, sizeof(saved));
        CHECK(InstallHook(base, name, redirect, &hookError) == INVALID_HOOK && hookError == ERR_RIP);
        CHECK(!std::memcmp(entry, saved, sizeof(saved)));
        std::puts("PASS KernelBase SetFileAttributesW rejected ERR_RIP, 9/9 bytes unchanged");
    } else {
        std::puts("SKIP KernelBase SetFileAttributesW has a different prologue");
    }

    const DWORD original = GetFileAttributesW(file.c_str());
    CHECK(original != INVALID_FILE_ATTRIBUTES && !(original & FILE_ATTRIBUTE_HIDDEN));
    std::memcpy(saved, fallback, sizeof(saved));
    hookError = ERR_NONE;
    const auto id = InstallHook(legacy, name, redirect, &hookError);
    CHECK(id != INVALID_HOOK && hookError == ERR_NONE);
    auto& pool = TrampolinePool::instance();
    pool.setBlock(false);
    CHECK(SetFileAttributesW(file.c_str(), FILE_ATTRIBUTE_HIDDEN) && attributeCalls == 1);
    const DWORD changed = GetFileAttributesW(file.c_str());
    CHECK(changed != INVALID_FILE_ATTRIBUTES && (changed & FILE_ATTRIBUTE_HIDDEN));
    CHECK(RemoveHook(id) && !std::memcmp(fallback, saved, sizeof(saved)));
    CHECK(SetFileAttributesW(file.c_str(), original) && attributeCalls == 1);
    CHECK(GetFileAttributesW(file.c_str()) == original);
    pool.setBlock(true);
    std::puts("PASS Kernel32 SetFileAttributesW fallback, hook called once, RemoveHook and file restored");
}

std::atomic_bool enteredFirst{}, releaseFirst{};

HANDLE WINAPI heldFirst(LPCWSTR path, Wide* out) {
    CHECK(HookLib::TrampolinePool::instance().activeExternalHookCalls() == 0);
    enteredFirst.store(true);
    releaseFirst.wait(false);
    return FindFirstFileW(path, out);
}

void externalHookCalls(const std::wstring& path) {
    auto& pool = HookLib::TrampolinePool::instance();
    const auto id = HookLib::InstallHook(GetModuleHandleW(L"kernelbase.dll"), "FindFirstFileW",
                                          reinterpret_cast<void*>(&heldFirst));
    CHECK(id != HookLib::INVALID_HOOK && pool.activeExternalHookCalls() == 0);
    pool.setBlock(false);
    std::thread worker([&] {
        Wide out{};
        HANDLE h = FindFirstFileW(path.c_str(), &out);
        CHECK(h != INVALID_HANDLE_VALUE && FindClose(h));
    });
    const auto limit = GetTickCount64() + 10000;
    while (!enteredFirst.load()) {
        CHECK(GetTickCount64() < limit);
        std::this_thread::yield();
    }
    pool.setBlock(true);
    CHECK(pool.activeExternalHookCalls() == 1);
    CHECK(HookLib::RemoveHook(id));
    CHECK(pool.activeExternalHookCalls() == 1);
    releaseFirst.store(true);
    releaseFirst.notify_one();
    worker.join();
    CHECK(pool.activeExternalHookCalls() == 0);
    std::puts("PASS activeExternalHookCalls self=0 blocked=1 removed=1 returned=0");

    // Acquire slots directly: forceUnlockBarrier clears the return addresses
    // that a live trampoline would otherwise need on its way back.
    pool.setBlock(false);
    std::barrier step(2);
    std::thread guards([&] {
        int keys[2]{};
        CHECK(pool.barrierInt(&keys[0]) && pool.barrierInt(&keys[1]));
        CHECK(pool.activeExternalHookCalls() == 0);
        step.arrive_and_wait();
        step.arrive_and_wait();
        pool.forceUnlockBarrier();
        pool.forceUnlockBarrier(); // A cleared slot must not be counted twice.
    });
    step.arrive_and_wait();
    pool.setBlock(true);
    CHECK(pool.activeExternalHookCalls() == 2);
    step.arrive_and_wait();
    guards.join();
    CHECK(pool.activeExternalHookCalls() == 0);
    std::puts("PASS forceUnlockBarrier self=0 external=2 cleared=0");
}

void hooked(TempDirectory& folder) {
    const auto w = folder.wide + L"\\*";
    const auto a = folder.name + "\\*.*";
    const auto names = readAnsi(a);
    const auto absent = folder.name + "\\missing-\x80\\*";
    Ansi narrowOut{};
    SetLastError(sentinel);
    HANDLE missing = FindFirstFileA(absent.c_str(), &narrowOut);
    const DWORD missingError = GetLastError();
    CHECK(missing == INVALID_HANDLE_VALUE);
    spdlog::create<spdlog::sinks::null_sink_mt>("usvfs");
    spdlog::create<spdlog::sinks::null_sink_mt>("hooks");
    HookLib::TrampolinePool::initialize();
    auto& pool = HookLib::TrampolinePool::instance();
    pool.setBlock(true);
    patchRoundTrip();
    attributeFallback(folder.made.front());
    snapshot = readWide(w);
    externalHookCalls(w);
    std::vector<HookLib::HOOKHANDLE> hooks;
    HMODULE base = GetModuleHandleW(L"kernelbase.dll");
    auto consumer = [&](const char* name, auto fn, Hook bit, LPVOID* detour) {
        auto id = HookLib::InstallDirectHook(base, name, reinterpret_cast<void*>(fn), detour);
        CHECK(runtime.recordConsumer(base, bit, id != HookLib::INVALID_HOOK));
        CHECK(HookLib::GetDetour(id) == std::atomic_ref(*detour).load());
        hooks.push_back(id);
    };
    consumer("FindNextFileW", nextW, NextW, &runtime.realFindNextFileW);
    consumer("FindClose", closeFind, Close, &runtime.realFindClose);
    auto install = [&](const char* name, auto fn, unsigned bit) {
        auto id = HookLib::InstallHook(base, name, reinterpret_cast<void*>(fn));
        CHECK(id != HookLib::INVALID_HOOK);
        runtime.hooks |= bit;
        hooks.push_back(id);
    };
    install("FindFirstFileW", firstW, FirstW);
    install("FindFirstFileA", firstA, FirstA);
    install("FindFirstFileExW", exW, ExW);
    install("FindFirstFileExA", exA, ExA);
    pool.setBlock(false);
    runtime.begin(2);
    CHECK(runtime.ready && runtime.ansiReady && runtime.activeMode() == 2);
    forwarded = 0;
    active = true;
    auto actual = readWide(w);
    CHECK(runtime.stats.hits == 1 && actual.size() == snapshot.size());
    for (size_t i = 0; i < actual.size(); ++i) CHECK(sameFields(snapshot[i], actual[i]));
    CHECK(readAnsi(a) == names);
    CHECK(runtime.stats.hits == 2);
    Wide out{};
    HANDLE h = FindFirstFileExW(w.c_str(), FindExInfoBasic, &out, FindExSearchNameMatch, nullptr, 0);
    CHECK(runtime.registry.isArenaPointer(h));
    active = false;
    CHECK(FindNextFileW(h, &out) && FindClose(h));
    CHECK(!FindClose(h) && GetLastError() == ERROR_INVALID_HANDLE);
    active = true;
    h = FindFirstFileExA(a.c_str(), FindExInfoStandard, &narrowOut, FindExSearchNameMatch, nullptr,
                          FIND_FIRST_EX_LARGE_FETCH);
    CHECK(runtime.registry.isArenaPointer(h));
    CHECK(FindNextFileA(h, &narrowOut) && FindClose(h));
    CHECK(runtime.stats.hits == 4);

    h = FindFirstFileW(w.c_str(), &out);
    CHECK(runtime.registry.isArenaPointer(h));
    pool.setBlock(true);
    const auto requests = runtime.stats.requests.load();
    HANDLE plain = FindFirstFileW(w.c_str(), &out);
    CHECK(plain != INVALID_HANDLE_VALUE && !runtime.registry.isArenaPointer(plain));
    CHECK(runtime.stats.requests == requests);
    CHECK(FindNextFileW(h, &out) && sameFields(snapshot.at(1), out));
    CHECK(FindClose(h) && !runtime.registry.live());
    CHECK(!FindNextFileW(h, &out) && GetLastError() == ERROR_INVALID_HANDLE);
    CHECK(!FindClose(h) && GetLastError() == ERROR_INVALID_HANDLE);
    pool.setBlock(false);
    CHECK(!forwarded && runtime.stats.hits == 5);

    outer = FindFirstFileW(w.c_str(), &out);
    nested = FindFirstFileW(w.c_str(), &out);
    CHECK(runtime.registry.isArenaPointer(outer) && runtime.registry.isArenaPointer(nested));
    CHECK(FindNextFileW(outer, &out) && sameFields(snapshot.at(1), out));
    CHECK(FindClose(outer) && !runtime.registry.live());
    outer = nested = nullptr;
    CHECK(nestedCalls == 2 && !forwarded && runtime.stats.hits == 7);
    std::puts("PASS InstallDirectHook setBlock(true), nested Next/Close, forwarded=0 hits=7");
    CHECK(FindClose(plain));
    std::puts("PASS setBlock(true) bypassed regular First and retained direct Next/Close");

    runtime.mode = 1;
    CHECK(readWide(w).size() == snapshot.size() && readAnsi(a) == names);
    CHECK(runtime.stats.checked == (snapshot.size() + 2) * 2);
    CHECK(runtime.stats.hits == 9 && !runtime.stats.different && !runtime.stats.pending);
    std::puts("PASS native W/A audit with 0xCC prefill, hits=9 different=0 pending=0");
    CHECK(readWide(folder.wide + L"\\\\*").size() == snapshot.size() && runtime.stats.hits == 10);
    CHECK(readAnsi(folder.name + "\\\\*") == names && runtime.stats.hits == 11);
    CHECK(runtime.stats.checked == (snapshot.size() + 2) * 4);
    CHECK(!runtime.stats.different && !runtime.stats.pending);
    std::puts("PASS FindFirstFileW/A double separator audit, hits=+2 different=0 pending=0");
    active = false;
    runtime.mode = 2;
    folder.add(L"\u00e9-file");
    snapshot = readWide(w);
    const auto native = readAnsi(a);
    active = true;
    h = FindFirstFileA(a.c_str(), &narrowOut);
    CHECK(h != INVALID_HANDLE_VALUE && !runtime.registry.isArenaPointer(h));
    CHECK(FindClose(h));
    CHECK(readAnsi(a) == native);
    SetLastError(sentinel);
    h = FindFirstFileA(absent.c_str(), &narrowOut);
    CHECK(h == INVALID_HANDLE_VALUE && GetLastError() == missingError);
    CHECK(!runtime.registry.live() && runtime.stats.hits == 11);
    active = false;
    for (auto it = hooks.rbegin(); it != hooks.rend(); ++it) CHECK(HookLib::RemoveHook(*it));
    std::printf("PASS six real Win32 hooks, ANSI via W=%d, synthetic Next=%llu Close=%llu\n",
                int(runtime.ansiReady), runtime.stats.next.load(), runtime.stats.close.load());
}
#endif

} // namespace

int main() {
    arguments();
    consumers();
    arena();
    exhaustion();
    concurrent();
    compare();
    concurrentAudit();
    ownerNextDuringClose();
    insideNativeClose();
    unauditedReuse();
    onceAtStartup();
    lateAudit();
    TempDirectory folder;
    background(folder);
    host(folder);
#ifdef FASTFIND_HOST_HOOKS
    hooked(folder);
#endif
    nonAscii(folder);
    std::puts("FastFind tests passed");
}
