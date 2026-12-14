#include "CRC.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>

// The optional static assembly relay models the two jumps without loading
// SKSE or touching game memory. All code here is linked into the test EXE.
extern "C" {
    extern const FastCRC::Function<std::uint32_t> sliced32 = &FastCRC::compute<std::uint32_t>;
    extern const FastCRC::Function<std::uint64_t> sliced64 = &FastCRC::compute<std::uint64_t>;
    std::uint32_t relay32(std::uint32_t*, std::uint32_t);
    std::uint32_t relay64(std::uint32_t*, std::uint64_t);
}

namespace
{
    template <typename Key>
    std::uint32_t sequential(std::uint32_t* out, Key key)
    {
        std::uint32_t value = 0;
        for (std::size_t i = 0; i < sizeof(Key); ++i) {
            value = (value >> 8) ^ FastCRC::slices[0][(value ^ key) & 255];
            key >>= 8;
        }
        return *out = value;
    }

    struct Sample
    {
        double ns;
        std::uint32_t checksum;
    };

    template <bool chain, typename Key>
    __declspec(noinline) Sample sample(FastCRC::Function<Key> func)
    {
        constexpr std::size_t count = 1 << 20;
        using Clock = std::chrono::steady_clock;
        std::uint32_t value = 0, sum = 0;
        Key key = 0;
        const auto start = Clock::now();
        for (std::size_t i = 0; i < count; ++i) {
            key += static_cast<Key>(0x9E3779B97F4A7C15ull);
            if constexpr (chain) {
                key ^= value;
            }
            func(&value, key);
            sum += value;
        }
        const auto elapsed = Clock::now() - start;
        return { std::chrono::duration<double, std::nano>(elapsed).count() / count, sum };
    }

    template <typename Key, bool chain>
    void compare(FastCRC::Function<Key> candidate)
    {
        std::array<double, 21> old{}, fast{};
        for (int i = -2; i < static_cast<int>(old.size()); ++i) {
            const bool swap = i % 2 != 0;
            const auto a = sample<chain, Key>(swap ? candidate : &sequential<Key>);
            const auto b = sample<chain, Key>(swap ? &sequential<Key> : candidate);
            if (a.checksum != b.checksum) {
                std::abort();
            }
            if (i >= 0) {
                old[i] = swap ? b.ns : a.ns;
                fast[i] = swap ? a.ns : b.ns;
            }
        }
        std::ranges::sort(old);
        std::ranges::sort(fast);
        const auto mid = old.size() / 2;
        std::printf("%zu-bit %-11s   %.3f -> %.3f ns/key  %.2fx\n", sizeof(Key) * 8,
                    chain ? "dependent" : "independent", old[mid], fast[mid], old[mid] / fast[mid]);
    }
}

int main()
{
    std::puts("Standalone C++ only, serial vs sliced, median of 21 alternating rounds");
    compare<std::uint32_t, false>(sliced32);
    compare<std::uint32_t, true>(sliced32);
    compare<std::uint64_t, false>(sliced64);
    compare<std::uint64_t, true>(sliced64);
    std::puts("Standalone C++ with a static two-jump relay for the sliced implementation");
    compare<std::uint32_t, false>(relay32);
    compare<std::uint32_t, true>(relay32);
    compare<std::uint64_t, false>(relay64);
    compare<std::uint64_t, true>(relay64);
}
