#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/ScopedImport.h"
#include "../suite/Compatibility.h"
#include "../oar/NameScanGate.h"
#include "PgRules.h"
#include <shlwapi.h>
#pragma comment(lib,"shlwapi.lib")
#include <mutex>

namespace startup::suite::PgRules {
    namespace {
        std::mutex lifetime;
        std::atomic<DWORD> owner{};
        Trial trial;
        OarNameScan::Gate gate;
        bool closed{},active{};

        BOOL WINAPI match(LPCWSTR path,LPCWSTR rule) {
            const auto id=GetCurrentThreadId();
            if (owner.load(std::memory_order_acquire)!=id || !path || !rule || !gate.begin(id))
                return PathMatchSpecW(path,rule);
            struct Leave { ~Leave() { gate.commit(0); } } leave;
            return trial.apply(path,rule,PathMatchSpecW);
        }
        ScopedImport call{"PathMatchSpecW",reinterpret_cast<void*>(&match)};
    }

    void start() {
        std::scoped_lock lock(lifetime);
        if (closed || active) return;
        if (!REL::Module::IsAE()) {
            compat::pg.report("runtime");
            return;
        }
        const auto mod=GetModuleHandleW(L"PGLite.dll");
        if (!call.resolve(mod,"SHLWAPI.dll") || !call.change(true)) {
            const bool restored=!call.attached || call.change(false);
            compat::pg.report("imports",0,0,0,!restored);
            SKSE::log::info("PG_RULES skipped=imports");
            return;
        }
        active=true;
        trial.audit=settings().audit(Module::PgRules);
        const auto tid=GetCurrentThreadId();
        gate.start(tid,trial.audit);
        owner.store(tid,std::memory_order_release);
        SKSE::log::info("PG_RULES installed=1 audit={} tid={}",trial.audit,tid);
    }

    void finish() {
        std::scoped_lock lock(lifetime);
        if (closed) return;
        closed=true;
        if (!active) return;
        owner.store(0,std::memory_order_release);
        const auto end=gate.finish();
        const int disabled=call.change(false)?0:1;
        if (end.busy) {
            compat::pg.report("busy",0,0,0,true);
            SKSE::log::error("PG_RULE_RESULT busy=1 disable={}",disabled);
            return;
        }
        compat::pg.finish(trial.audit,trial.checked,trial.used,trial.different,end.other || disabled!=0);
        SKSE::log::info("PG_RULE_RESULT visits={} eligible={} used={} checked={} matched={} different={} other={} disable={} sequence={:016x}",
            trial.visits,trial.eligible,trial.used,trial.checked,trial.matched,trial.different,
            int(end.other),int(disabled),trial.sequence);
    }
}
