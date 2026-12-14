#pragma once
#include <algorithm>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <thread>
#include <vector>

namespace startup::patterns {
// Classify immutable inputs. Keep the original order for all side effects.
// A failed run returns an empty result so the consumer can use its normal path.
// A vector of bytes (not vector<bool>) permits writes to neighboring indexes.
struct Batch {
    std::vector<std::uint8_t> flags;
    unsigned workers{};
    bool ready(std::size_t n) const noexcept {
        return n && flags.size() == n;
    }
};

template <class PureTest>
Batch classify(std::size_t count, const PureTest& test, unsigned limit = 6) noexcept {
    if (!count || limit == 0) return {};
    try {
        const auto hardware = std::thread::hardware_concurrency();
        constexpr std::size_t chunk = 128;
        const auto blocks = (count - 1) / chunk + 1;
        const auto workers = std::min<std::size_t>({blocks, limit, 16,
                                                   std::max(1u, hardware / 2)});
        Batch result{std::vector<std::uint8_t>(count), static_cast<unsigned>(workers)};
        std::atomic<std::size_t> next{};
        std::atomic_bool interrupted{};
        const auto work = [&]() noexcept {
            try {
                while (!interrupted.load(std::memory_order_relaxed)) {
                    const auto block = next.fetch_add(1, std::memory_order_relaxed);
                    if (block >= blocks) return;
                    const auto begin = block * chunk;
                    const auto end = begin + std::min(chunk, count - begin);
                    for (std::size_t i = begin; i < end; ++i)
                        result.flags[i] = static_cast<bool>(test(i));
                }
            } catch (...) {
                interrupted.store(true, std::memory_order_relaxed);
            }
        };
        {
            std::vector<std::jthread> readers;
            readers.reserve(workers - 1);
            for (unsigned i = 1; i < workers; ++i) readers.emplace_back(work);
            work();
        } // Join all readers before publishing the result or dropping it.
        if (interrupted.load(std::memory_order_relaxed)) return {};
        return result;
    } catch (...) {
        return {};
    }
}
} // namespace startup::patterns
