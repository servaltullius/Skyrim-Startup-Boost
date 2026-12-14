#pragma once

#include <algorithm>
#include <condition_variable>
#include <cstddef>
#include <mutex>
#include <optional>
#include <thread>
#include <type_traits>
#include <utility>
#include <vector>

namespace startup {
    // Prepare on workers, consume on the calling thread. An empty result asks the
    // caller to use its original path. A slow early job bounds outstanding work.
    template<class T, class Prepare, class Consume>
    std::size_t ordered(std::size_t count, std::size_t workers, std::size_t window,
                        Prepare prepare, Consume consume)
    {
        static_assert(std::is_nothrow_move_constructible_v<T>);
        static_assert(std::is_nothrow_destructible_v<T>);
        window = (std::min)(window, count);
        workers = (std::min)(workers, window);
        const auto original = [&]() {
            for (std::size_t i = 0; i < count; ++i)
                consume(i, std::optional<T>{});
            return std::size_t{0};
        };
        if (!workers || count < 2) return original();

        struct Slot {
            std::optional<T> value;
            bool ready{false};
        };
        std::vector<Slot> ring;
        std::vector<std::jthread> pool;
        try {
            ring.resize(window);
            pool.reserve(workers);
        } catch (...) {
            return original();
        }
        std::mutex gate;
        std::condition_variable changed;
        std::size_t issue = 0, retired = 0;
        bool stop = false;
        // Wake and join before any state captured by the workers is destroyed.
        struct Join {
            std::mutex& gate;
            std::condition_variable& changed;
            bool& stop;
            std::vector<std::jthread>& pool;
            ~Join() {
                {
                    std::lock_guard lock(gate);
                    stop = true;
                }
                changed.notify_all();
                pool.clear();
            }
        } join{gate, changed, stop, pool};

        const auto work = [&]() {
            for (;;) {
                std::size_t i;
                {
                    std::unique_lock lock(gate);
                    changed.wait(lock, [&] {
                        return stop || issue == count || issue - retired < window;
                    });
                    if (stop || issue == count) return;
                    i = issue++;
                }
                auto& slot = ring[i % window];
                try {
                    auto data = prepare(i);
                    if (data) slot.value.emplace(std::move(*data));
                } catch (...) {
                    // A failed job must still publish its slot.
                }
                {
                    std::lock_guard lock(gate);
                    slot.ready = true;
                }
                changed.notify_all();
            }
        };
        for (std::size_t i = 0; i < workers; ++i) {
            try { pool.emplace_back(work); }
            catch (...) { break; }
        }
        if (pool.empty()) return original();
        for (std::size_t i = 0; i < count; ++i) {
            auto& slot = ring[i % window];
            {
                std::unique_lock lock(gate);
                changed.wait(lock, [&] { return slot.ready; });
            }
            consume(i, std::move(slot.value));
            slot.value.reset();
            {
                std::lock_guard lock(gate);
                slot.ready = false;
                ++retired;
            }
            changed.notify_all();
        }
        return pool.size();
    }
}
