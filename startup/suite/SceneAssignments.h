#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <mutex>

namespace startup::suite::SceneRegistry {
    // Result of the NG 2.17.1 map insertion, as returned through the caller's slot.
    struct Result {
        void* node;
        std::uint8_t inserted;
    };
    static_assert(offsetof(Result, inserted) == 8);

    struct Worker {
        inline static thread_local Worker* current{};
        Worker* previous = current;
        std::unique_lock<std::mutex> value;
        Worker() { current = this; }
        Worker(const Worker&) = delete;
        ~Worker() { current = previous; }
    };

    struct Registry {
        std::mutex tree;
        std::array<std::mutex, 256> values;
        unsigned inserted{}, existing{}, invalid{};

        template<class Insert>
        Result* assign(Worker& worker, Result* slot, Insert insert) {
            // The preceding caller-side assignment has completed. Never acquire
            // the tree or another value lock while holding a value lock.
            worker.value = {};
            Result* result;
            {
                std::lock_guard lock(tree);
                result = insert();
                if (result != slot || !result || !result->node || result->inserted > 1) {
                    ++invalid;
                    return result;
                }
                if (result->inserted) ++inserted;
                else ++existing;
            }
            // The caller immediately stores Scene* after returning. A second
            // writer for the same node must wait until the next call or exit.
            const auto index = (reinterpret_cast<std::uintptr_t>(result->node) >> 4) % values.size();
            worker.value = std::unique_lock(values[index]);
            return result;
        }
    };
}
