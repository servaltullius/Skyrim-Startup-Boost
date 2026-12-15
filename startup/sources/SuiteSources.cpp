#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include "MissFilter.h"
#ifdef STARTUP_OVERLAP_STUDY
#include "../walkcache/OverlapStudy.h"
#endif
#ifdef STARTUP_LOADER_STUDY
#include "../vmsync/LoaderStudy.h"
#endif
#include <intrin.h>
#include <atomic>
#include <chrono>

namespace startup::suite::SourceLists {
    namespace {
        using List = RE::TESFileArray;
        using File = RE::TESFile;
        using Table = RE::BSTArray<List*>;
        using Add = List* (*)(List*, File*);
        using Construct = List* (*)(List*, List*, File*);
        using Clock = std::chrono::steady_clock;
        static_assert(sizeof(List) == 16 && sizeof(Table) == 24);

        std::array<void*, 1> targets{};
        HMODULE provider{};
        Add native{};
        Construct construct{};
        Table* table{};
        bool installed{}, audit{}, busy{};
        std::atomic_bool active{};
        std::recursive_mutex gate;
        MissFilter<List> filter;
        DWORD owner{};
        struct {
            std::uint64_t calls{}, candidates{}, checked{}, skipped{}, hits{}, added{}, different{}, growth{};
            std::chrono::nanoseconds addTime{}, hitTime{}, fastTime{};
        } stats;

        std::uint64_t digest(std::uint64_t h, const void* bytes, std::size_t n) {
            auto p = static_cast<const unsigned char*>(bytes);
            while (n--) h = (h ^ *p++) * 1099511628211ull;
            return h;
        }

        // Compare ordered content across launches without logging addresses or file names.
        std::uint64_t snapshot() {
            auto h = std::uint64_t{14695981039346656037ull};
            for (auto* list : *table) {
                if (!list || (list->size() && !list->data())) return 0;
                const auto n = list->size();
                h = digest(h, &n, sizeof(n));
                for (auto* file : *list) {
                    if (!file) return 0;
                    const auto length = strnlen(file->fileName, sizeof(file->fileName));
                    if (length == sizeof(file->fileName)) return 0;
                    h = digest(h, file->fileName, length + 1);
                }
            }
            return h;
        }

        void stop() {
            ++stats.different;
            active = false;
        }

        List* add(List* list, File* file) {
            if (!active.load()) return native(list, file);
            std::lock_guard lock(gate);
            if (!active.load()) return native(list, file);
            HMODULE caller{};
            if (!owner) {
                owner = GetCurrentThreadId();
#ifdef STARTUP_ROOT_TRIAL
                RootTrial::source();
#endif
#ifdef STARTUP_OVERLAP_STUDY
                OverlapStudy::source();
#endif
#ifdef STARTUP_LOADER_STUDY
                LoaderStudy::begin();
#endif
            }
            if (busy || owner != GetCurrentThreadId() || !list || !file ||
                !GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                                    reinterpret_cast<LPCWSTR>(_ReturnAddress()), &caller) || caller != provider ||
                table->size() > table->capacity() || (table->size() && !table->data()) ||
                !filter.sync({table->data(), table->size()})) {
                stop();
                return native(list, file);
            }

            busy = true;
            struct Reset { ~Reset() { busy = false; } } reset;
            ++stats.calls;
            const auto before = table->size();
            const bool absent = filter.absent(*list, file);
            if (absent) ++stats.candidates;
            const bool full = before == table->capacity();
            if (absent && full) ++stats.growth;
            // Keep the engine's own growth policy and a continuing native sample.
            const bool sample = stats.candidates <= 128 || stats.candidates % 256 == 0;
            const auto begin = Clock::now();
            if (absent && !audit && !full && !sample) {
                auto* storage = RE::malloc<List>();
                if (storage && active && table->size() == before && table->capacity() > before) {
                    auto* row = construct(storage, list, file);
                    // Never repeat an append on failure. Only publish complete
                    // lists to an already allocated slot under LoadAccel's lock.
                    if (active && table->size() == before && table->capacity() > before &&
                        row == storage && filter.matches(row, *list, file)) {
                        table->push_back(row);
                        ++stats.skipped;
                        stats.fastTime += Clock::now() - begin;
                        return row;
                    }
                    // The ctor owns its backing storage. Never attempt to
                    // free an unexpected pointer or publish a partial row.
                    if (!row) RE::free(storage);
                } else if (storage) RE::free(storage);
                stop();
            }
            auto* row = native(list, file);
            const auto elapsed = Clock::now() - begin;
            if (absent) ++stats.checked;
            if (table->size() == before) {
                ++stats.hits;
                stats.hitTime += elapsed;
                if (absent) stop();
            } else {
                ++stats.added;
                stats.addTime += elapsed;
                if (table->size() != before + 1 || table->back() != row ||
                    !filter.matches(row, *list, file)) stop();
            }
            return row;
        }
    }

    void start() {
        using namespace startup::modules;
        audit = settings().audit(Module::SourceLists);
        provider = GetModuleHandleW(L"LoadAccel.dll");
        const auto base = REL::Module::get().base();
        auto* entry = reinterpret_cast<void*>(REL::ID(14569).address());
        auto* ctor = reinterpret_cast<const Byte*>(base + 0x1DD000);
        const auto ctorHash = sha256({ctor, 64});
        // 1.6.1170 WithFileAdded and LoadAccel 0.3.3 stage 3 only. Do
        // not install before LoadAccel has wrapped the engine call sites.
        if (!provider || GetModuleHandleW(L"FasterSaveAndStartupLoading.dll") ||
            sha256(read(imagePath(provider))) != "09BB5E695F9B0885C1FCE28BF1283B5E7085F0AD996EF59F5A75B4BA5098D31C" ||
            sha256(read(L"Data/SKSE/Plugins/LoadAccel.ini")) != "657ABA800CB61D49E144EF5F2AF26E65CED9B0A6430E82D1835B452BA205C721" ||
            digest(14695981039346656037ull, entry, 391) != 0x5295487682E7F584ull ||
            ctorHash != "D644D6B6942154B4DF0FE330BF92DBBAF96F93611DA15084002A5BCC14AE4A30") {
            SKSE::log::warn("SOURCE_SKIP incompatible build or settings");
            return;
        }
        table = reinterpret_cast<Table*>(base + 0x20FBB68);
        construct = reinterpret_cast<Construct>(base + 0x1DD000);
        targets[0] = entry;
        installed = SuiteMinHook::initialize() == MH_OK &&
                    MH_CreateHook(entry, reinterpret_cast<void*>(&add), reinterpret_cast<void**>(&native)) == MH_OK &&
                    SuiteMinHook::enableTargets(targets) == MH_OK;
        active = installed;
#ifdef STARTUP_ROOT_TRIAL
        if (installed) RootTrial::start();
#endif
        SKSE::log::info("SOURCE_START installed={} audit={} ctor={}", installed, audit, ctorHash);
    }

    void finish() {
        if (!installed) return;
        active = false;
        const auto status = SuiteMinHook::disableTargets(targets);
        std::lock_guard lock(gate);
        auto us = [](auto duration) { return std::chrono::duration_cast<std::chrono::microseconds>(duration).count(); };
        SKSE::log::info("SOURCE_DONE disable={} calls={} candidates={} checked={} skipped={} hits={} added={} "
                        "different={} growth={} add_us={} hit_us={} fast_us={} rows={} digest={}",
                        int(status), stats.calls, stats.candidates, stats.checked, stats.skipped, stats.hits, stats.added,
                        stats.different, stats.growth, us(stats.addTime), us(stats.hitTime), us(stats.fastTime),
                        table->size(), stats.different ? 0 : snapshot());
    }
}
