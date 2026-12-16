#pragma once
#include "../suite/SuiteMinHook.h"
#include <string_view>

namespace startup::suite::FclCompletion {
    // A failed Create has no hook. A failed Apply keeps the created trampoline.
    // Never re-create it or repeat an unconfirmed rollback.
    template<class Create, class Verify, class Report>
    bool installClock(std::span<void* const> target, Create create, Verify verify, Report report) {
        bool created=false;
        for (int pass=1; pass<=2; ++pass) {
            if (pass==2 && !verify()) {
                report(pass, HookAttempt{"revalidate"}, MH_ERROR_UNSUPPORTED_FUNCTION);
                return false;
            }
            if (!created) {
                const auto status=create();
                if (status!=MH_OK) {
                    report(pass, HookAttempt{"create"}, status);
                    if (status!=MH_ERROR_MEMORY_ALLOC) return false;
                    continue;
                }
                created=true;
            }
            HookAttempt trace;
            const auto status=SuiteMinHook::enableTargets(target,&trace);
            report(pass,trace,status);
            if (status==MH_OK) return true;
            if (std::string_view(trace.stage)!="apply" || trace.rollback!=MH_OK ||
                (status!=MH_ERROR_MEMORY_ALLOC && status!=MH_ERROR_MEMORY_PROTECT)) return false;
        }
        return false;
    }
}
