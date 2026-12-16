#pragma once
#include "../suite/SuiteMinHook.h"
#include <atomic>
#include <string_view>

namespace startup::suite::FclCompletion {
    // A failed Create has no hook. A failed Apply keeps the created trampoline.
    // Never re-create it or repeat an unconfirmed rollback.
    template<class Create, class Verify, class Report>
    void installClock(std::span<void* const> target, std::atomic_bool& active, Create create, Verify verify, Report report) {
        bool created=false;
        for (int pass=1; pass<=2; ++pass) {
            if (pass==2 && !verify()) {
                report(pass, HookAttempt{"revalidate"}, MH_ERROR_UNSUPPORTED_FUNCTION);
                return;
            }
            if (!created) {
                const auto status=create();
                if (status!=MH_OK) {
                    report(pass, HookAttempt{"create"}, status);
                    if (status!=MH_ERROR_MEMORY_ALLOC) return;
                    continue;
                }
                created=true;
            }
            HookAttempt trace;
            const auto status=SuiteMinHook::enableTargets(target,&trace);
            // The menu must own cleanup even if diagnostic output throws.
            if (status==MH_OK) active.store(true, std::memory_order_release);
            report(pass,trace,status);
            if (status==MH_OK) return;
            if (std::string_view(trace.stage)!="apply" || trace.rollback!=MH_OK ||
                (status!=MH_ERROR_MEMORY_ALLOC && status!=MH_ERROR_MEMORY_PROTECT)) return;
        }
    }
}
