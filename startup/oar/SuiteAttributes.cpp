#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "EntryAttributes.h"
#include <SKSE/IAT.h>
#include <chrono>

namespace startup::suite::OarProjects {
    namespace {
        using Clock = std::chrono::steady_clock;
        struct Scan {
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
                    s.entries.open(h, ok ? name : L"", ok ? static_cast<WIN32_FIND_DATAW*>(out) : nullptr);
                });
        }
        BOOL WINAPI next(HANDLE h, LPWIN32_FIND_DATAW data) {
            return enumerate([&] { return FindNextFileW(h, data); },
                [&](Scan& s, BOOL ok) {
                    ++s.advances;
                    s.entries.next(h, ok ? data : nullptr);
                });
        }
        BOOL WINAPI closeSearch(HANDLE h) {
            if (current && !current->failed) current->entries.close(h);
            return FindClose(h);
        }
        BOOL WINAPI get(LPCWSTR path, GET_FILEEX_INFO_LEVELS level, LPVOID out) {
            auto* s = current;
            if (!s || s->failed) return GetFileAttributesExW(path, level, out);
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
            const auto ok = GetFileAttributesExW(path, level, out);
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
                    if (!i.slot || !i.original || *i.slot != i.original) return false;
                }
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

    void withAttributes(std::uintptr_t image, void(*load)(void*), void* self) {
        Scan s;
        s.audit = settings().auditFileAttributes || settings().audit(Module::OarProjects);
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
        SKSE::log::info("OAR_SCAN audit={} restored={} failed={} opens={} advances={} queries={} matched={} "
                        "checks={} served={} different={} status_us={} enum_us={}",
                        s.audit, restored, s.failed, s.opens, s.advances, s.queries, s.matched, s.checks,
                        s.served, s.different, us(s.status), us(s.enumeration));
    }
}
