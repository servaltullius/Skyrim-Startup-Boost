#pragma once

#include <MinHook.h>
#include <algorithm>
#include <mutex>
#include <span>
#include <vector>

namespace startup::suite {
    struct HookAttempt {
        const char* stage{"validate"};
        MH_STATUS rollback{MH_UNKNOWN};
        DWORD snapshotError{};
    };
    inline thread_local DWORD lastSnapshotFailure{};
    // MinHook has one queue per linked copy. All changes to created targets
    // go through this lock, including rollback of partially applied batches.
    class SuiteMinHook {
        inline static std::mutex mutex;
        inline static std::vector<void*> enabled;
        inline static bool rollbackPending{};

        static bool isEnabled(void* target) noexcept {
            return std::find(enabled.begin(), enabled.end(), target) != enabled.end();
        }

        static MH_STATUS change(std::span<void* const> targets, bool enable, HookAttempt* trace=nullptr) noexcept {
            std::lock_guard lock(mutex);
            if (std::find(targets.begin(), targets.end(), nullptr) != targets.end())
                return MH_ERROR_NOT_EXECUTABLE;
            if (targets.empty()) return MH_OK;
            if (rollbackPending) {
                if (trace) trace->stage="prior-rollback";
                const auto status = MH_ApplyQueued();
                if (status != MH_OK) return status;
                rollbackPending = false;
            }
            if (enable) {
                if (trace) trace->stage="reserve";
                try { enabled.reserve(enabled.size() + targets.size()); }
                catch (...) { return MH_ERROR_MEMORY_ALLOC; }
            }
            const auto queue = enable ? MH_QueueEnableHook : MH_QueueDisableHook;
            auto restore = [](std::span<void* const> batch) {
                for (auto target : batch) {
                    if (isEnabled(target)) MH_QueueEnableHook(target);
                    else MH_QueueDisableHook(target);
                }
            };
            if (trace) trace->stage="queue";
            for (std::size_t i = 0; i < targets.size(); ++i) {
                const auto status = queue(targets[i]);
                if (status != MH_OK) {
                    restore(targets.first(i));
                    return status;
                }
            }
            if (trace) {
                trace->stage="apply";
                lastSnapshotFailure=0;
            }
            const auto status = MH_ApplyQueued();
            if (trace) trace->snapshotError=lastSnapshotFailure;
            if (status != MH_OK) {
                // Reset even the unprocessed suffix, then undo any committed
                // prefix. Never mix a failed rollback with a new request.
                restore(targets);
                const auto rollback = MH_ApplyQueued();
                if (trace) trace->rollback=rollback;
                rollbackPending = rollback != MH_OK;
                return status;
            }
            for (auto target : targets) {
                if (!enable) std::erase(enabled, target);
                else if (!isEnabled(target)) enabled.push_back(target);
            }
            return MH_OK;
        }

    public:
        static MH_STATUS initialize() noexcept {
            std::lock_guard lock(mutex);
            static const auto status = MH_Initialize();
            return status == MH_ERROR_ALREADY_INITIALIZED ? MH_OK : status;
        }
        static MH_STATUS enableTargets(std::span<void* const> targets, HookAttempt* trace=nullptr) noexcept {
            return change(targets, true, trace);
        }
        static MH_STATUS disableTargets(std::span<void* const> targets) noexcept {
            return change(targets, false);
        }
    };
}
