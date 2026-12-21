#pragma once
#include "PluginFilter.h"
#include "../suite/Compatibility.h"

namespace startup::suite::KidFilter {
    namespace {
        using Predicate=bool(*)(const void*,const void*);
        constexpr compat::Feature feature{"KID",L"po3_KeywordItemDistributor.dll","plugin_filter"};
        using Criteria=bool(*)(const void*,const void*,const void*);
        Predicate native{};
        Criteria original{};
        Site site;
        void* target{};
        bool installed{},audit{};
        std::atomic_bool enabled{};
        // KID uses parallel workers. Separate hot counters per worker and
        // use only atomic fields when observing them from the menu thread.
        struct alignas(64) Stats {
            std::atomic_uint checked{},used{},different{},busy{};
            unsigned tested{},calls{};
        };
        Stats workers[128];
        std::atomic_uint slots{};
        template<class Original>
        inline bool select(const void* item,const void* group,Original fallback) {
            const auto form=item?field<const void*>(item):nullptr;
            if (!form || !enabled.load()) return fallback();
            const auto begin=field<const Byte*>(group);
            const auto bytes=field<std::uintptr_t>(group,8)-reinterpret_cast<std::uintptr_t>(begin);
            const auto id=field<std::uint32_t>(form,0x14);
            const auto answer=match(begin,bytes,id);
            if (answer==Decision::native) return fallback();
            thread_local const unsigned slot=slots.fetch_add(1);
            if (slot>=std::size(workers)) return fallback();
            auto& stats=workers[slot];
            stats.busy.store(1);
            struct Exit { Stats& s; ~Exit(){s.busy.store(0,std::memory_order_release);} } exit{stats};
            if (!enabled.load()) return fallback();
            const bool pass=answer==Decision::accept;
            const unsigned sample=1u<<(unsigned(pass)+2*((id>>24)==0xfe)+4*(bytes>0x50));
            if (audit || !(stats.tested&sample) || (++stats.calls&255)==0) {
                const bool value=fallback();
                ++stats.checked;
                if (value!=pass) {
                    ++stats.different;
                    enabled.store(false);
                } else stats.tested|=sample;
                return value;
            }
            // A slot has a single writer. Closing reads only atomics.
            stats.used.store(stats.used.load(std::memory_order_relaxed)+1,std::memory_order_relaxed);
            return pass;
        }
        bool predicate(const void* capture,const void* group) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=site.caller || !capture || !group)
                return native(capture,group);
            const auto ref=field<const void*>(capture);
            return select(ref?field<const void*>(ref):nullptr,group,[&]{return native(capture,group);});
        }
        bool criteria(const void* rule,const void* keyword,const void* item) {
            auto fallback=[&]{return original(rule,keyword,item);};
            if (!rule || !keyword || field<float>(rule,0x48)!=1.0f || field<const void*>(rule,0x38) ||
                field<const void*>(rule)!=field<const void*>(rule,8)) return fallback();
            return select(item,static_cast<const Byte*>(rule)+0x18,fallback);
        }
        Site inspectFilter() {
            return Reader{{PluginImage::mapped(GetModuleHandleW(feature.dll))}}.find();
        }
    }
    inline bool start(bool compare) {
        if (!GetModuleHandleW(feature.dll)) return false;
        // This adapter reads the engine's form, file flags and indices.
        // The legacy 3.4.0 route is selected independently in SuiteKid.
        if (REL::Module::get().version()!=SKSE::RUNTIME_SSE_1_6_1170) {
            feature.report("runtime");
            return false;
        }
        site=inspectFilter();
        if (!site) {
            feature.report("unsupported");
            return false;
        }
        audit=compare;
        target=reinterpret_cast<void*>(site.criteria?site.criteria:site.predicate);
        auto callback=site.criteria?reinterpret_cast<void*>(&criteria):reinterpret_cast<void*>(&predicate);
        auto trampoline=site.criteria?reinterpret_cast<void**>(&original):reinterpret_cast<void**>(&native);
        installed=SuiteMinHook::initialize()==MH_OK &&
            MH_CreateHook(target,callback,trampoline)==MH_OK && *trampoline &&
            inspectFilter()==site && SuiteMinHook::enableTargets({&target,1})==MH_OK;
        if (!installed) feature.report("hook");
        else enabled.store(true);
        return true;
    }
    inline void finish() {
        if (!installed) return;
        enabled.store(false);
        const auto status=SuiteMinHook::disableTargets({&target,1});
        bool busy=false;
        std::uint64_t compared{},used{},different{};
        for (const auto& w:workers) {
            busy|=w.busy.load()!=0;
            compared+=w.checked.load();
            used+=w.used.load();
            different+=w.different.load();
        }
        SKSE::log::info("KID_FILTER workers={} criteria={} disable={}",slots.load(),int(site.criteria!=0),int(status));
        feature.finish(audit,compared,used,different,busy || status!=MH_OK);
    }
}
