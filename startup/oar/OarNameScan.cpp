#include "PCH.h"
#include "../suite/Compatibility.h"
#include "../suite/SuiteModules.h"
#include "../suite/SuiteMinHook.h"
#include "NameScanSite.h"
#include "NameScanGate.h"
#include "Refresh.h"
#include "RefreshSite.h"
#include <intrin.h>
#include <mutex>

namespace startup::suite::OarNameScan {
    extern "C" {
        void OarEntryBX();
        void OarEntryDI();
        void OarEntryBX_R14();
        void OarEntryDI_RDX();
        void* OarNameNative{};
        std::uintptr_t OarNameReturn{};
    }

    namespace {
        std::mutex lifetime;
        bool closed{},installed{};
        Gate gate;
        void* target{};
        Gate refreshGate;
        OarRefresh::Trial refresh;
        OarRefresh::Action nativeRefresh{};
        OarRefresh::Site refreshSite{};
        bool refreshing{};

        void onRefresh(void* fn,void* list) {
            if (reinterpret_cast<std::uintptr_t>(_ReturnAddress())!=refreshSite.caller ||
                !refreshGate.begin(GetCurrentThreadId())) return nativeRefresh(fn,list);
            struct Finish { ~Finish(){ refreshGate.commit(0); } } finish;
            refresh.apply(fn,list,nativeRefresh);
        }

        void startRefresh(HMODULE mod,DWORD owner) {
            if (!settings().allows(Module::OarBatch)) return;
            const OarRefresh::Reader image{PluginImage::mapped(mod)};
            refreshSite=image.find(OarRefresh::Reader::kernelLocks());
            if (!refreshSite) {
                compat::refresh.report("unsupported");
                SKSE::log::info("OAR_REFRESH skipped=unsupported");
                return;
            }
            void* sites[]{reinterpret_cast<void*>(refreshSite.action)};
            HookAttempt trace;
            if (SuiteMinHook::initialize()!=MH_OK ||
                MH_CreateHook(sites[0],reinterpret_cast<void*>(&onRefresh),
                              reinterpret_cast<void**>(&nativeRefresh))!=MH_OK ||
                !nativeRefresh || SuiteMinHook::enableTargets(sites,&trace)!=MH_OK) {
                compat::refresh.report("hook");
                SKSE::log::warn("OAR_REFRESH skipped=hook stage={} rollback={}",trace.stage,int(trace.rollback));
                return;
            }
            refreshing=true;
            refresh.partition=refreshSite.partition;
            refresh.audit=settings().audit(Module::OarNameScan) || settings().audit(Module::OarBatch);
            refreshGate.start(owner,refresh.audit);
            SKSE::log::info("OAR_REFRESH installed=1 audit={} tid={}",refresh.audit,owner);
        }

        void finishRefresh() {
            if (!refreshing) return;
            const auto end=refreshGate.finish();
            void* sites[]{reinterpret_cast<void*>(refreshSite.action)};
            const auto disabled=SuiteMinHook::disableTargets(sites);
            if (end.busy) {
                compat::refresh.report("busy",0,0,0,true);
                SKSE::log::error("OAR_REFRESH_RESULT busy=1 disable={}",int(disabled));
                return;
            }
            compat::refresh.finish(refresh.audit,refresh.checked,refresh.eligible-refresh.checked,refresh.different,end.other || disabled!=MH_OK);
            SKSE::log::info("OAR_REFRESH_LONG supported={} eligible={} checked={}",
                int(refresh.partition),refresh.large,refresh.largeChecked);
            SKSE::log::info("OAR_REFRESH_RESULT visits={} eligible={} checked={} different={} other={} disable={}",
                refresh.visits,refresh.eligible,refresh.checked,refresh.different,int(end.other),int(disabled));
        }
    }

    extern "C" std::uint32_t OarSelectPrefix(const void* element,const void* array,const char* path,
                                              std::size_t length,std::uint64_t index) noexcept {
        return gate.select(GetCurrentThreadId(),element,array,path,length,index);
    }

    void start() {
        std::scoped_lock lock(lifetime);
        if (closed || target || refreshSite) return;
        const auto mod=GetModuleHandleW(L"OpenAnimationReplacer.dll");
        if (!mod || OarProjects::usesProjectHooks()) {
            if (settings().allows(Module::OarBatch)) compat::refresh.report("runtime_or_existing");
            compat::names.report("absent_runtime_or_existing");
            SKSE::log::info("OAR_NAMES_SCAN skipped=absent_runtime_or_existing");
            return;
        }
        // On 1.5.97 this runs at InputLoaded, not on the data-loading thread.
        const auto owner=REL::Module::IsSE()?Gate::firstCaller:GetCurrentThreadId();
        const auto site=Reader::inspect(mod,true).find();
        startRefresh(mod,owner);
        if (!site) {
            compat::names.report("unsupported");
            SKSE::log::info("OAR_NAMES_SCAN skipped=unsupported");
            return;
        }
        target=reinterpret_cast<void*>(site.getter);
        OarNameReturn=site.after;
        constexpr decltype(&OarEntryBX) entries[]{nullptr,&OarEntryBX,&OarEntryDI,&OarEntryBX_R14,&OarEntryDI_RDX};
        const auto entry=entries[static_cast<int>(site.loop)];
        void* targets[]{target};
        HookAttempt trace;
        if (SuiteMinHook::initialize()!=MH_OK ||
            MH_CreateHook(target,reinterpret_cast<void*>(entry),&OarNameNative)!=MH_OK ||
            !OarNameNative || SuiteMinHook::enableTargets(targets,&trace)!=MH_OK) {
            compat::names.report("hook");
            SKSE::log::warn("OAR_NAMES_SCAN skipped=hook stage={} rollback={}",trace.stage,int(trace.rollback));
            return;
        }
        installed=true;
        if (IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE))
            gate.session.blocks=&OarBlockPrefix;
        gate.start(owner,settings().audit(Module::OarNameScan));
        SKSE::log::info("OAR_NAMES_SCAN installed=1 audit={} tid={} form={}",
                        gate.session.audit,owner,name(site.loop));
    }

    void finish() {
        std::scoped_lock lock(lifetime);
        if (closed) return;
        closed=true;
        const auto end=gate.finish();
        finishRefresh();
        if (!installed) return;
        void* targets[]{target};
        const auto disabled=SuiteMinHook::disableTargets(targets);
        // Never free the trampoline. A late call can still be in flight.
        if (end.busy) {
            compat::names.report("busy",0,0,0,true);
            SKSE::log::error("OAR_NAMES_RESULT busy=1 disable={}",int(disabled));
            return;
        }
        auto& session=gate.session;
        session.close();
        compat::names.finish(session.audit,session.checked,session.skipped,session.different,end.other || disabled!=MH_OK);
        SKSE::log::info("OAR_NAMES_BLOCK avx2={} loops={} possible={}",int(session.blocks!=nullptr),
                        session.blockLoops,session.blockSkipped);
        SKSE::log::info("OAR_NAMES_RESULT loops={} visits={} checked={} skipped={} possible={} largest={} "
                        "fallback={} different={} other={} disable={}",session.loops,session.visits,
                        session.checked,session.skipped,session.possible,session.largest,session.fallback,
                        session.different,int(end.other),int(disabled));
    }
}
