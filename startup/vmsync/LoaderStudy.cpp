#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include "LoaderStudy.h"

namespace startup::suite::LoaderStudy {
    namespace {
        using Table = History<65536>;
        using CI = void(*)(void**, const char*, std::uint32_t, std::uint32_t);
        using CS = void(*)(const char**, const char*);
        CI originalCI{};
        CS originalCS{};
        std::array<void*, 2> targets{};
        std::unique_ptr<Table> ci, cs;
        Work work;
        bool installed{};
        std::size_t active{};

        template<class T, class F>
        void measure(Lookup& row, const std::unique_ptr<Table>& table, T** out, const char* text,
                     std::uint32_t bucket, std::size_t size, F invoke) {
            auto& w = *current;
            w.inLookup = true;
            const auto before = Clock::now();
            std::string_view key;
            char copy[Table::limit];
            if (table && text && out) {
                if (&row == &w.cs) size = strnlen(text, Table::limit + 1);
                if (size && size <= Table::limit) {
                    std::memcpy(copy, text, size);
                    key = {copy, size};
                }
            }
            const auto start = Clock::now();
            invoke();
            const auto end = Clock::now();
            const auto elapsed = end - start;
            row.all.add(elapsed);
            if (table) {
                if (key.empty() || !*out) ++row.excluded;
                else {
                    auto result = table->observe(key, bucket, reinterpret_cast<std::uintptr_t>(*out));
                    if (result == Match::repeat) row.repeat.add(elapsed);
                    if (result == Match::changed) row.changed.add(elapsed);
                }
            }
            w.probe += (start - before) + (Clock::now() - end);
            w.inLookup = false;
        }
        void insensitive(void** out, const char* text, std::uint32_t bucket, std::uint32_t size) {
            if (!current || current->inLookup) return originalCI(out, text, bucket, size);
            measure(current->ci, ci, out, text, bucket, size, [&]{ originalCI(out, text, bucket, size); });
        }
        void exact(const char** out, const char* text) {
            if (!current || current->inLookup) return originalCS(out, text);
            measure(current->cs, cs, out, text, 0, 0, [&]{ originalCS(out, text); });
        }
        auto us(Duration d) { return std::chrono::duration_cast<std::chrono::microseconds>(d).count(); }
        void report(const char* name, const Lookup& l) {
            SKSE::log::info("POOL_LOOKUP kind={} calls={} native_us={} excluded={} repeat={} repeat_us={} changed={} changed_us={}",
                name, l.all.calls, us(l.all.elapsed), l.excluded, l.repeat.calls, us(l.repeat.elapsed),
                l.changed.calls, us(l.changed.elapsed));
        }
    }

    void install() {
        const bool audit = settings().audit(Module::VMSync);
        if (audit) {
            ci = std::make_unique<Table>();
            cs = std::make_unique<Table>();
        }
        const auto init = SuiteMinHook::initialize();
        // Address Library and the AE 1170 runtime function table must agree.
        // These are live-image digests collected at kInputLoaded on two launches.
        auto bind = [&](std::uint64_t id, std::uint32_t rva, std::size_t length,
                        std::string_view expected, auto callback, auto& native) {
            auto* p = reinterpret_cast<StartupShaders::Byte*>(REL::ID(id).address());
            const auto address = reinterpret_cast<DWORD64>(p);
            DWORD64 base{};
            auto* range = RtlLookupFunctionEntry(address, &base, nullptr);
            if (!range || base != REL::Module::get().base() || address != base + rva ||
                range->BeginAddress != rva || range->EndAddress != rva + length ||
                (id == 69175 && std::memcmp(p, "\x48\x89\x4C\x24\x08\x55", 6))) {
                SKSE::log::info("LOADER_PIN id={} skip=true unexpected_entry", id);
                return;
            }
            const auto hash = modules::sha256({p, length});
            if (hash != expected || init != MH_OK) {
                SKSE::log::info("LOADER_PIN id={} skip=true init={} hash={}", id, int(init), hash);
                return;
            }
            auto status = MH_CreateHook(p, reinterpret_cast<void*>(callback), reinterpret_cast<void**>(&native));
            if (status == MH_OK) targets[active++] = p;
            SKSE::log::info("LOADER_PIN id={} skip=false status={}", id, int(status));
        };
        bind(69201, 0xCEE1F0, 285, "0691780A11EDD8638DFA905804210958A6D87E6F23E77A2FAE86818BB251AFC3", insensitive, originalCI);
        bind(69175, 0xCECA70, 1299, "6F34319737B88DA534FAF0B598EBBDBCE25BA288DA77B464A30BF3FE843A945A", exact, originalCS);
        const auto status = SuiteMinHook::enableTargets(std::span(targets).first(active));
        installed = true;  // The VM timers have no dependency on either string entry.
        SKSE::log::info("POOL_START installed={} audit={}", active == 2 && status == MH_OK, audit);
    }

    void begin() {
        if (!installed) return;
        current = &work;
        work.start = Clock::now();
    }

    void finish() {
        if (!installed) return;
        const auto end = Clock::now();
        auto* w = current;
        current = nullptr;
        const auto status = SuiteMinHook::disableTargets(std::span(targets).first(active));
        if (!w) {
            SKSE::log::error("POOL_END wrong_thread_or_no_loader");
            return;
        }
        ci.reset();
        cs.reset();
        report("ci", w->ci);
        report("cs", w->cs);
        SKSE::log::info("POOL_END disable={} thread={} span_us={} probe_us={} quest={} quest_us={} "
            "clear={} clear_us={} prepare={} prepare_us={} admission={} admission_us={} nested_us={}",
            int(status), GetCurrentThreadId(), us(end - w->start), us(w->probe),
            w->quest.calls, us(w->quest.elapsed), w->clear.calls, us(w->clear.elapsed),
            w->prepareClear.calls, us(w->prepareClear.elapsed), w->admission.calls, us(w->admission.elapsed), us(w->nested));
    }
}
