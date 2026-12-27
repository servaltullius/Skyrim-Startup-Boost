#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "EntryAttributes.h"
#include <SKSE/IAT.h>
#include <chrono>
#ifdef STARTUP_PHASE3
#include "Discovery.h"
#include <future>
#endif

namespace startup::suite::OarProjects {
    namespace {
        using Clock = std::chrono::steady_clock;
#ifdef STARTUP_PHASE3
        constexpr auto meshes = L"data\\meshes";
        struct Pending {
            std::mutex mutex;
            std::future<std::pair<Discovery, Clock::duration>> task;
        };
        Pending& pending() {
            // Never join an unfinished task under the DLL unload lock.
            static auto* work = new Pending;
            return *work;
        }
#endif
        struct Scan {
#ifdef STARTUP_PHASE3
            std::optional<Discovery> tree;
            Clock::duration walk{}, validation{};
            std::uint64_t skipped{};

            void consume() {
                auto& work = pending();
                std::scoped_lock lock(work.mutex);
                if (!work.task.valid() || work.task.wait_for(std::chrono::seconds(0)) != std::future_status::ready)
                    return;
                auto [snapshot, duration] = work.task.get();
                walk = duration;
                const auto begin = Clock::now();
                if (snapshot.valid(meshes)) tree.emplace(std::move(snapshot));
                validation = Clock::now() - begin;
            }
#endif
            EntryAttributes entries;
            bool audit{}, failed{};
            std::uint64_t opens{}, advances{}, queries{}, matched{}, checks{}, served{}, different{};
            Clock::duration status{}, enumeration{};
        };
        // Only the synchronous traversal on OAR's startup thread participates.
        // Condition readers and other asynchronous work always use Win32.
        thread_local Scan* current{};

        template<class Call, class Record>
        auto enumerate(Call call, Record record) {
            auto* scan = current;
            if (!scan || scan->failed) return call();
            const auto begin = Clock::now();
            const auto result = call();
            const auto error = GetLastError();
            scan->enumeration += Clock::now() - begin;
            try { record(*scan, result); }
            catch (...) { scan->failed = true; }
            SetLastError(error);
            return result;
        }

        HANDLE WINAPI first(LPCWSTR name, FINDEX_INFO_LEVELS level, LPVOID out, FINDEX_SEARCH_OPS op,
                            LPVOID filter, DWORD flags) {
            return enumerate([&] { return FindFirstFileExW(name, level, out, op, filter, flags); },
                [&](Scan& s, HANDLE h) {
                    ++s.opens;
                    const bool ok = name && h != INVALID_HANDLE_VALUE && op == FindExSearchNameMatch &&
                                    (level == FindExInfoBasic || level == FindExInfoStandard);
#ifdef STARTUP_PHASE3
                    if (s.tree && ok) s.tree->opened(name);
#endif
                    s.entries.open(h, ok ? name : L"", ok ? static_cast<WIN32_FIND_DATAW*>(out) : nullptr);
                });
        }
        BOOL WINAPI next(HANDLE h, LPWIN32_FIND_DATAW data) {
            return enumerate([&] {
                auto ok = FindNextFileW(h, data);
#ifdef STARTUP_PHASE3
                auto* s = current;
                if (ok && s && s->tree && !s->audit && !s->failed) {
                    const auto* parent = s->entries.parent(h);
                    while (ok && parent) {
                        const auto error = GetLastError();
                        bool skip{};
                        try { skip = s->tree->skip(*parent, *data); }
                        catch (...) { s->failed = true; }
                        SetLastError(error);
                        if (!skip) break;
                        ++s->skipped;
                        ok = FindNextFileW(h, data);
                    }
                }
#endif
                return ok;
            },
                [&](Scan& s, BOOL ok) {
                    ++s.advances;
                    s.entries.next(h, ok ? data : nullptr);
                });
        }
        BOOL WINAPI closeSearch(HANDLE h) {
            if (current && !current->failed) current->entries.close(h);
            return FindClose(h);
        }
        // What OAR called before. MissingFiles may have put its own function there.
        decltype(&GetFileAttributesExW) attributes{&GetFileAttributesExW};
        BOOL WINAPI get(LPCWSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
            auto* s = current;
            if (!s || s->failed) return attributes(path, level, out);
            ++s->queries;
            const auto* candidate = s->entries.take(path && out && level == GetFileExInfoStandard ? path : L"");
            if (candidate) {
                ++s->matched;
                if (!s->audit && s->matched > 128 && s->matched % 256 != 0) {
                    *static_cast<WIN32_FILE_ATTRIBUTE_DATA*>(out) = *candidate;
                    ++s->served;
                    return TRUE;
                }
            }
            const auto begin = Clock::now();
            const auto ok = attributes(path, level, out);
            const auto error = GetLastError();
            if (candidate) {
                s->status += Clock::now() - begin;
                ++s->checks;
                if (!ok || !EntryAttributes::same(*candidate, *static_cast<WIN32_FILE_ATTRIBUTE_DATA*>(out))) {
                    ++s->different;
                    s->failed = true;
                }
            }
            SetLastError(error);
            return ok;
        }

        struct Import {
            const char* name;
            void* callback;
            void** slot{};
            void* original{};
            bool changed{};

            bool swap(bool install) {
                DWORD protect{}, ignored{};
                if (!VirtualProtect(slot, sizeof(*slot), PAGE_READWRITE, &protect)) return false;
                void* from = install ? original : callback;
                void* to = install ? callback : original;
                const bool success = InterlockedCompareExchangePointer(slot, to, from) == from;
                if (success) changed = install;
                const bool restored = VirtualProtect(slot, sizeof(*slot), protect, &ignored) != FALSE;
                return success && restored;
            }
        };

        struct Imports {
            Import items[4]{
                {"FindFirstFileExW", reinterpret_cast<void*>(&first)},
                {"FindNextFileW", reinterpret_cast<void*>(&next)},
                {"FindClose", reinterpret_cast<void*>(&closeSearch)},
                {"GetFileAttributesExW", reinterpret_cast<void*>(&get)}
            };

            bool install(std::uintptr_t image) {
                const auto module = reinterpret_cast<REX::W32::HMODULE>(image);
                const auto kernel = GetModuleHandleW(L"kernel32.dll");
                for (auto& i : items) {
                    i.slot = SKSE::GetIATPtr<void*>(module, "KERNEL32.dll", i.name);
                    i.original = reinterpret_cast<void*>(GetProcAddress(kernel, i.name));
                    if (!i.slot || !i.original) return false;
#ifdef STARTUP_MISSING_FILES
                    if (MissingFiles::owns(*i.slot)) i.original = *i.slot;
#endif
                    if (*i.slot != i.original) return false;
                }
                attributes = reinterpret_cast<decltype(attributes)>(items[3].original);
                for (auto& i : items) if (!i.swap(true)) return false;
                return true;
            }
            bool restore() {
                bool ok = true;
                for (auto& i : items) if (i.changed && !i.swap(false)) ok = false;
                return ok;
            }
            ~Imports() { current = nullptr; restore(); }
        };
    }

#ifdef STARTUP_PHASE3
    void prepare() {
        if (!supportedImage()) {
            SKSE::log::info("OAR_DISCOVERY skipped=absent_or_unsupported");
            return;
        }
        auto& work = pending();
        std::scoped_lock lock(work.mutex);
        if (!work.task.valid()) work.task = std::async(std::launch::async, [] {
            const auto begin = Clock::now();
            Discovery tree(meshes);
            return std::make_pair(std::move(tree), Clock::now() - begin);
        });
    }
#endif

    void withAttributes(std::uintptr_t image, void(*load)(void*), void* self) {
        Scan s;
        s.audit = settings().auditFileAttributes || settings().audit(Module::OarProjects);
#ifdef STARTUP_PHASE3
        if (settings().discoverRoots) {
            try { s.consume(); }
            catch (const std::exception& e) { SKSE::log::warn("OAR_DISCOVERY exception={}", e.what()); }
            if (!s.tree) SKSE::log::info("OAR_DISCOVERY fallback=native");
        }
#endif
        Imports imports;
        if (!imports.install(image)) {
            SKSE::log::warn("OAR_SCAN skipped=imports restored={}", imports.restore());
            return load(self);
        }
        current = &s;
        load(self);
        current = nullptr;
        const bool restored = imports.restore();
        auto us = [](auto d) { return std::chrono::duration_cast<std::chrono::microseconds>(d).count(); };
#ifdef STARTUP_PHASE3
        if (s.tree) {
            SKSE::log::info("OAR_DISCOVERY dirs={} expected={} observed={} matches={} skipped={} walk_us={} validate_us={}",
                            s.tree->directories(), s.tree->expected(), s.tree->observed(), s.tree->matches(),
                            s.skipped, us(s.walk), us(s.validation));
        }
#endif
        SKSE::log::info("OAR_SCAN audit={} restored={} failed={} opens={} advances={} queries={} matched={} "
                        "checks={} served={} different={} status_us={} enum_us={}",
                        s.audit, restored, s.failed, s.opens, s.advances, s.queries, s.matched, s.checks,
                        s.served, s.different, us(s.status), us(s.enumeration));
    }
}
