#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "CastTable.h"
#include <SKSE/IAT.h>
#include <atomic>
#include <bit>

namespace startup::suite::DynamicCastCache {
    namespace {
        using Cast = decltype(&RE::RTDynamicCast);
        Cast native{};
        void** slot{};
        Address image{};
        Range code, constants, descriptors;
        bool audit{}, installed{};
        std::atomic_bool active{};
        std::atomic_uint assigned{}, mismatches{}, overflow{};
        struct alignas(64) Stats {
            std::atomic_uint64_t hits{}, misses{}, bypass{}, checks{}, negative{}, ticks{};
            std::atomic_uint64_t special{}, caller{}, type{}, external{}, layout{};
        };
        struct Lane {
            Stats stats;
            Table<> cache;
        };
        // One writer per lane. A late call can finish after kDataLoaded,
        // so keep storage alive and take an atomic snapshot of counters.
        Lane lanes[64]{};
        thread_local Lane* local{};
        thread_local bool allocated{};

        Range range(REL::Segment::Name name) {
            const auto s = REL::Module::get().segment(name);
            return {s.address(), s.size()};
        }

        Address tableOf(void* p) noexcept {
            __try { return *static_cast<const Address*>(p); }
            __except (GetExceptionCode() == EXCEPTION_ACCESS_VIOLATION ?
                      EXCEPTION_EXECUTE_HANDLER : EXCEPTION_CONTINUE_SEARCH) { return 0; }
        }
        bool eligible(Address table) noexcept {
            using namespace RE::RTTI;
            if (!constants.contains(table - sizeof(Address), 2 * sizeof(Address))) return false;
            const auto ptr = reinterpret_cast<const Address*>(table)[-1];
            if (!constants.contains(ptr, sizeof(CompleteObjectLocator))) return false;
            const auto& col = *reinterpret_cast<const CompleteObjectLocator*>(ptr);
            const auto hierarchy = image + col.classDescriptor.offset();
            if (!constants.contains(hierarchy, sizeof(ClassHierarchyDescriptor))) return false;
            const auto& desc = *reinterpret_cast<const ClassHierarchyDescriptor*>(hierarchy);
            return fixedLayout(std::bit_cast<std::uint32_t>(col.signature), col.ctorDispOffset,
                               std::bit_cast<std::uint32_t>(desc.attributes));
        }

        constexpr auto relaxed = std::memory_order_relaxed;
        void add(std::atomic_uint64_t& value, std::uint64_t n = 1) noexcept {
            value.store(value.load(relaxed) + n, relaxed);
        }
        void* cast(void* object, std::int32_t delta, void* from, void* to, std::int32_t reference) {
            if (!active.load()) return native(object, delta, from, to, reference);
            if (!allocated) {
                const auto id = assigned.fetch_add(1);
                if (id < std::size(lanes)) local = &lanes[id];
                allocated = true;
            }
            if (!local) {
                overflow.fetch_add(1, relaxed);
                return native(object, delta, from, to, reference);
            }
            auto& s = local->stats;
            const auto src = reinterpret_cast<Address>(from);
            const auto dst = reinterpret_cast<Address>(to);
            auto bypass = [&](std::atomic_uint64_t& reason) {
                add(reason);
                add(s.bypass);
                return native(object, delta, from, to, reference);
            };
            if (!object || reference || delta) return bypass(s.special);
            if (!code.contains(reinterpret_cast<Address>(_ReturnAddress()))) return bypass(s.caller);
            if (!descriptors.contains(src) || !descriptors.contains(dst)) return bypass(s.type);
            const auto table = tableOf(object);
            if (!constants.contains(table)) return bypass(s.external);
            const Key key{static_cast<std::uint32_t>(table - image),
                          static_cast<std::uint32_t>(src - image),
                          static_cast<std::uint32_t>(dst - image)};
            const auto input = reinterpret_cast<Address>(object);
            if (const auto entry = local->cache.find(key)) {
                const auto predicted = reinterpret_cast<void*>(entry->apply(input));
                const auto hit = s.hits.load(relaxed) + 1;
                s.hits.store(hit, relaxed);
                if (!predicted) add(s.negative);
                if (!audit && hit > 32 && hit % 1024) return predicted;
                LARGE_INTEGER begin{}, end{};
                QueryPerformanceCounter(&begin);
                auto* actual = native(object, delta, from, to, reference);
                QueryPerformanceCounter(&end);
                add(s.ticks, end.QuadPart - begin.QuadPart);
                add(s.checks);
                if (actual != predicted) {
                    active = false;
                    mismatches.fetch_add(1);
                }
                return actual;
            }
            auto* actual = native(object, delta, from, to, reference);
            if (eligible(table) && local->cache.insert(key, input, reinterpret_cast<Address>(actual)))
                add(s.misses);
            else {
                add(s.layout);
                add(s.bypass);
            }
            return actual;
        }

        // The suite owns only the game's import while it still points to us.
        bool replace(void* expected, void* value) {
            DWORD previous{}, ignored{};
            if (!VirtualProtect(slot, sizeof(*slot), PAGE_READWRITE, &previous)) return false;
            const auto before = InterlockedCompareExchangePointer(slot, value, expected);
            if (!VirtualProtect(slot, sizeof(*slot), previous, &ignored))
                SKSE::log::error("CAST_PROTECTION restore_failed=1");
            return before == expected;
        }
    }

    void start() {
        if (installed || GetModuleHandleW(L"FasterSaveAndStartupLoading.dll")) {
            SKSE::log::info("CAST_SKIP duplicate=1");
            return;
        }
        image = REL::Module::get().base();
        code = range(REL::Segment::textx);
        constants = range(REL::Segment::rdata);
        descriptors = range(REL::Segment::data);
        const auto runtime = GetModuleHandleW(L"VCRUNTIME140.dll");
        if (runtime) native = reinterpret_cast<Cast>(GetProcAddress(runtime, "__RTDynamicCast"));
        slot = SKSE::GetIATPtr<void*>("VCRUNTIME140.dll", "__RTDynamicCast");
        audit = settings().audit(Module::DynamicCastCache);
        if (!native || !slot || !code.size || !constants.size || !descriptors.size ||
            *slot != reinterpret_cast<void*>(native) ||
            !replace(reinterpret_cast<void*>(native), reinterpret_cast<void*>(&cast))) {
            SKSE::log::info("CAST_SKIP unavailable_or_owned=1");
            return;
        }
        installed = true;
        active = true;
        SKSE::log::info("CAST_START audit={}", audit);
    }

    void finish() {
        if (!installed) return;
        active = false;
        const auto restored = replace(reinterpret_cast<void*>(&cast), reinterpret_cast<void*>(native));
        std::uint64_t hits{}, negative{}, misses{}, bypass{}, checks{}, ticks{}, peak{};
        std::uint64_t special{}, caller{}, type{}, external{}, layout{};
        for (const auto& lane : lanes) {
            const auto& s = lane.stats;
            hits += s.hits.load();
            negative += s.negative.load();
            misses += s.misses.load();
            bypass += s.bypass.load();
            checks += s.checks.load();
            special += s.special.load();
            caller += s.caller.load();
            type += s.type.load();
            external += s.external.load();
            layout += s.layout.load();
            const auto elapsed = s.ticks.load();
            ticks += elapsed;
            if (elapsed > peak) peak = elapsed;
        }
        LARGE_INTEGER frequency{};
        QueryPerformanceFrequency(&frequency);
        SKSE::log::info("CAST_DONE restored={} hits={} negative={} misses={} bypass={} checks={} different={} threads={} overflow={} native_us={} peak_us={} special={} caller={} type={} external={} layout={}",
            restored, hits, negative, misses, bypass, checks, mismatches.load(), assigned.load(), overflow.load(),
            ticks * 1000000 / frequency.QuadPart, peak * 1000000 / frequency.QuadPart,
            special, caller, type, external, layout);
    }
}
