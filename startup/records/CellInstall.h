#pragma once
#include "../suite/SuiteMinHook.h"
#include <string_view>

namespace startup::suite::ModexCells {
    // Created trampolines survive a rolled-back batch. Reuse only our own
    // prefix and only if the exact same code and dependencies are still live.
    template<class Create, class Verify, class Enable, class Report>
    bool installCells(Create create, Verify verify, Enable enable, Report report) {
        constexpr const char* names[]{"cache","seek","insert"};
        unsigned created=0;
        for (int pass=1;pass<=2;++pass) {
            if (pass==2 && !verify()) {
                report(pass,HookAttempt{"revalidate"},MH_ERROR_UNSUPPORTED_FUNCTION);
                return false;
            }
            while (created<3) {
                const auto result=create(created);
                if (result==MH_OK) { ++created; continue; }
                report(pass,HookAttempt{names[created]},result);
                if (result!=MH_ERROR_MEMORY_ALLOC) return false;
                break;
            }
            if (created<3) continue;
            HookAttempt trace;
            const auto result=enable(trace);
            if (result==MH_OK) return true;
            report(pass,trace,result);
            if (std::string_view(trace.stage)!="apply" || trace.rollback!=MH_OK ||
                (result!=MH_ERROR_MEMORY_ALLOC && result!=MH_ERROR_MEMORY_PROTECT)) return false;
        }
        return false;
    }
}
