#include "PCH.h"
#include "../suite/SuiteModules.h"
#include "../suite/ScopedImport.h"
#include "../suite/Compatibility.h"
#include "PgRules.h"
#include <shlwapi.h>
#pragma comment(lib,"shlwapi.lib")
#include <mutex>

namespace startup::suite::PgRules {
    namespace {
        std::mutex lifetime;
        Turn turn;
        bool closed{},active{};

        BOOL WINAPI match(LPCWSTR path,LPCWSTR rule) {
            return turn.apply(GetCurrentThreadId(),path,rule,PathMatchSpecW);
        }
        ScopedImport call{"PathMatchSpecW",reinterpret_cast<void*>(&match)};
    }

    void start() {
        std::scoped_lock lock(lifetime);
        if (closed || active) return;
        const auto mod=GetModuleHandleW(L"PGLite.dll");
        if (!call.resolve(mod,"SHLWAPI.dll") || !call.change(true)) {
            const bool restored=!call.attached || call.change(false);
            compat::pg.report("imports",0,0,0,!restored);
            SKSE::log::info("PG_RULES skipped=imports");
            return;
        }
        active=true;
        const bool audit=settings().audit(Module::PgRules);
        // PGLite also matches a few paths on worker threads, and those can
        // come first. Without the data thread's ID every thread takes turns.
        const auto tid=dataThread();
        turn.start(tid,audit);
        SKSE::log::info("PG_RULES installed=1 audit={} tid={}",audit,tid);
    }

    void finish() {
        std::scoped_lock lock(lifetime);
        if (closed) return;
        closed=true;
        if (!active) return;
        const int disabled=call.change(false)?0:1;
        const auto trial=turn.finish();
        compat::pg.finish(trial.audit,trial.checked,trial.used,trial.different,disabled!=0);
        SKSE::log::info("PG_RULE_RESULT visits={} eligible={} used={} checked={} matched={} different={} passed={} disable={} sequence={:016x}",
            trial.visits,trial.eligible,trial.used,trial.checked,trial.matched,trial.different,trial.passed,disabled,trial.sequence);
    }
}
