#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "../combo/MatchModule.h"
#include "QueryCandidates.h"
#include <chrono>
#ifdef STARTUP_KID_TRIAL
#include "KidTrial.h"
extern "C" {
    extern void* const KidLoops[19][2];
    void* KidResume[19]{};
    void* KidAdvance[19]{};
}
#endif

namespace startup::suite::KidQueries {
    namespace {
        using Array = RE::BSTArray<RE::BGSKeyword*>;
        using Clock = std::chrono::steady_clock;
        using Handler = void(*)(Message*);
        using Find = RE::BGSKeyword*(*)(const Array&, const std::string&, bool);
        using Depends = bool(*)(const void*, void*, void*);
        Handler handler{};
        Find findKeyword{};
        Depends dependsOn{};
#ifdef STARTUP_KID_TRIAL
        using Sanitize = void(*)(std::string&);
        Sanitize originalPath{};
        std::uintptr_t kidBase{};
        std::array<void*, 4 + 2 * 19> targets{};
#else
        std::array<void*, 3> targets{};
#endif
        bool installed{};

#ifdef STARTUP_KID_TRIAL
        struct Work : kidtrial::Validation {
            kidtrial::Search search;
            const kidtrial::Row* expected{};
            std::uint64_t paths{}, pathUsed{}, pathChecks{}, words{}, indexed{}, observed{}, probes{};
            Clock::duration pathTime{}, nativePath{}, wordTime{}, nativeWord{};
            Clock::time_point sent;
            Candidates<Array> keywords;
            Misses misses;
            bool audit{}, searching{};
            std::uint64_t queries{}, total{}, candidates{}, checks{};
#else
        struct Work {
            Candidates<Array> keywords;
            Misses misses;
            bool audit{}, searching{}, failed{};
            std::uint64_t queries{}, total{}, candidates{}, checks{}, different{};
#endif
            std::uint64_t roots{}, visits{}, hits{}, verified{};
            Clock::duration lookup{}, dependencies{}, reference{};
            bool check(std::uint64_t call) const { return audit || call <= 128 || call % 64 == 0; }
        };
        thread_local Work* current{};

#ifdef STARTUP_KID_TRIAL
        void sanitize(std::string& value) {
            auto* w = current;
            if (!w || w->failed) return originalPath(value);
            const auto start = Clock::now();
            std::string result;
            bool usable{};
            try {
                usable = kidtrial::sanitize(value, result, reinterpret_cast<int(*)(int)>(kidBase + 0xcd510));
            } catch (...) { w->failed = true; }
            ++w->paths;
            w->pathUsed += usable;
            w->pathTime += Clock::now() - start;
            if (!usable || w->check(w->pathUsed)) {
                const auto before = Clock::now();
                originalPath(value);
                w->nativePath += Clock::now() - before;
                if (usable) { ++w->pathChecks; w->compare(result, value); }
                return;
            }
            // KID owns the allocation. Shrink only, never swap CRT buffers.
            std::memcpy(value.data(), result.data(), result.size());
            value.resize(result.size());
        }

        extern "C" const kidtrial::Row* KidSelect(const std::string& word) noexcept {
            using Row = kidtrial::Row;
            const auto first = *reinterpret_cast<const Row* const*>(kidBase + 0x17f450);
            const auto last = *reinterpret_cast<const Row* const*>(kidBase + 0x17f458);
            auto* w = current;
            if (!w || w->failed) return first;
            const auto start = Clock::now();
            ++w->words;
            const Row* selected{};
            try { selected = w->search.select(first, last, word, w->probes); }
            catch (...) { w->failed = true; return first; }
            w->wordTime += Clock::now() - start;
            if (word.size() < 3 || !w->search.ready()) return first;
            if (!w->check(++w->indexed)) return selected;
            // Force the actual native scan. RBX at the common increment is
            // either the hit row or the end pointer, including a null value.
            w->expected = selected;
            w->sent = Clock::now();
            return first;
        }

        extern "C" void KidObserve(const kidtrial::Row* actual) noexcept {
            auto* w = current;
            if (!w || !w->expected) return;
            w->nativeWord += Clock::now() - w->sent;
            ++w->observed;
            w->compare(w->expected, actual);
            w->expected = nullptr;
        }
#endif

        RE::BGSKeyword* lookup(const Array& values, const std::string& id, bool skipEditorID) {
            auto* w = current;
            if (!w || w->failed) return findKeyword(values, id, skipEditorID);
            const auto before = Clock::now();
            const Array* selected{};
            try { selected = w->keywords.select(values, std::string_view(id.c_str())); }
            catch (...) { w->failed = true; }
            if (!selected) {
                w->failed = true;
                return findKeyword(values, id, skipEditorID);
            }
            // Leave the editor-ID map, reverse scan and comparison locale in KID.
            auto* result = findKeyword(*selected, id, skipEditorID);
            w->lookup += Clock::now() - before;
            w->total += values.size();
            w->candidates += selected->size();
            if (w->check(++w->queries)) {
                ++w->checks;
                const auto start = Clock::now();
                auto* native = findKeyword(values, id, skipEditorID);
                w->reference += Clock::now() - start;
                if (native != result) { ++w->different; w->failed = true; }
                return native;
            }
            return result;
        }

        bool depends(const void* node, void* destination, void* path) {
            auto* w = current;
            if (!w || w->failed) return dependsOn(node, destination, path);
            if (!w->searching) {
                const auto start = Clock::now();
                ++w->roots;
                w->misses.begin(destination, path);
                w->searching = true;
                const bool result = dependsOn(node, destination, path);
                w->searching = false;
                w->dependencies += Clock::now() - start;
                return result;
            }
            // The original owns all graph nodes and all writes to the path.
            if (!w->misses.same(destination, path)) return dependsOn(node, destination, path);
            ++w->visits;
            const bool repeated = w->misses.known(node);
            if (repeated) {
                if (!w->check(++w->hits)) return false;
                ++w->verified;
            }
            const bool found = dependsOn(node, destination, path);
            if (!found) w->misses.remember(node);
            else if (repeated) { ++w->different; w->failed = true; }
            return found;
        }

        void receive(Message* m) {
            if (!m || m->type != SKSE::MessagingInterface::kDataLoaded || current) return handler(m);
            std::unique_ptr<Work> work;
            try { work = std::make_unique<Work>(); }
            catch (...) { return handler(m); }
            auto& w = *work;
            w.audit = settings().audit(Module::KidQueries);
            struct Reset { ~Reset() { current = nullptr; } } reset;
            current = &w;
            handler(m);
            current = nullptr;
            auto us = [](auto d) { return std::chrono::duration_cast<std::chrono::microseconds>(d).count(); };
#ifdef STARTUP_KID_TRIAL
            SKSE::log::info("KID_SEARCH paths={} used={} path_checks={} path_us={} path_ref_us={} "
                "words={} indexed={} observed={} probes={} word_us={} word_ref_us={}",
                w.paths, w.pathUsed, w.pathChecks, us(w.pathTime), us(w.nativePath), w.words,
                w.indexed, w.observed, w.probes, us(w.wordTime), us(w.nativeWord));
#endif
            SKSE::log::info("QUERY_RESULT audit={} failed={} queries={} total={} candidates={} checks={} "
                "different={} roots={} visits={} hits={} verified={} lookup_us={} reference_us={} deps_us={}",
                w.audit, w.failed, w.queries, w.total, w.candidates, w.checks, w.different,
                w.roots, w.visits, w.hits, w.verified, us(w.lookup), us(w.reference), us(w.dependencies));
        }
    }

    void start() {
        // KID 3.4.0.1. Check all three entry points before changing any of them.
        const auto image = modules::confirmed(L"po3_KeywordItemDistributor.dll",
            "E7526B84193E04CAB0B73735698311A36C0851C3726C7EF6CF57E2C6AA2065CE", 0x9ac00, 3270,
            "858690D95112E64013AB62405A760DDDD958C96A9FC71E2C6CB9FF75B04F9346");
        auto same = [&](std::size_t offset, std::size_t size, std::string_view digest) {
            return modules::sha256(StartupShaders::View{
                reinterpret_cast<const StartupShaders::Byte*>(image + offset), size}) == digest;
        };
        if (!image || !same(0x5a8a0, 394, "6E2322EE9B765E56638636BD5ADACB95A7FF108223D23D4CA1B232EBF11CAB33")
                   || !same(0x904a0, 595, "370325D0B50054795F230399C5A8BEF913169BF3E0EABC0E4D64980B4942F1E6")) {
            SKSE::log::info("QUERY_START skipped=absent_or_unsupported");
            return;
        }
#ifdef STARTUP_KID_TRIAL
        if (!same(0x46f80, 0x4743d-0x46f80, "19D42141C1F51F9E801CCED38E9D7293562EB304E7CA00C31185AC4808599B20")
            || !same(0xcd510, 0x2c, "AA3CD213223C9B521C698A2EA9A499879F8FAEF9F2C1FE252E275B5F2A9FA2DE")
            || !same(0x7b520, 0x8de10-0x7b520, "09FC59839B943743EFB22EF58ECB543F3DCC3527B52E32E830F1D0A3096B2874")) {
            SKSE::log::info("QUERY_START skipped=unsupported_trial");
            return;
        }
        kidBase = image;
#endif
        auto bind = [&](unsigned i, std::size_t offset, auto callback, auto& original) {
            targets[i] = reinterpret_cast<void*>(image + offset);
            return MH_CreateHook(targets[i], reinterpret_cast<void*>(callback),
                                 reinterpret_cast<void**>(&original)) == MH_OK;
        };
        installed = SuiteMinHook::initialize() == MH_OK && bind(0, 0x9ac00, receive, handler)
            && bind(1, 0x5a8a0, lookup, findKeyword) && bind(2, 0x904a0, depends, dependsOn)
#ifdef STARTUP_KID_TRIAL
            && bind(3, 0x46f80, sanitize, originalPath)
            && [&] {
                for (unsigned i = 0; i < std::size(KidLoops); ++i) {
                    const auto rva = i ? 0x7c9b0 + (i - 1) * 0x1030 : 0x7b520;
                    void* unused{};
                    KidResume[i] = reinterpret_cast<void*>(image + rva + 7);
                    if (!bind(4+2*i, rva, KidLoops[i][0], unused) ||
                        !bind(5+2*i, rva+0x10d, KidLoops[i][1], KidAdvance[i])) return false;
                }
                return true;
            }()
#endif
            && SuiteMinHook::enableTargets(targets) == MH_OK;
        SKSE::log::info("QUERY_START installed={}", installed);
    }

    void finish() {
        if (installed) SKSE::log::info("QUERY_END disable={}", int(SuiteMinHook::disableTargets(targets)));
    }
}
