// SPDX-License-Identifier: GPL-3.0-or-later
// Live, read-only membership checks for LoadAccel. No cached results or pointers.
#pragma once
#include <cstdint>
#if defined(_MSC_VER) && defined(_M_X64)
#  include <intrin.h>
#  include <immintrin.h>
#endif

namespace verified_search
{
    inline bool available()
    {
#if defined(_MSC_VER) && defined(_M_X64)
        int regs[4]{};
        __cpuid(regs, 0);
        if (regs[0] < 7) return false;
        __cpuidex(regs, 1, 0);
        constexpr int avxAndOS = (1 << 27) | (1 << 28);
        if ((regs[2] & avxAndOS) != avxAndOS || (_xgetbv(0) & 0xe6) != 0xe6) return false;
        __cpuidex(regs, 7, 0);
        return (regs[1] & (1 << 16)) != 0;
#else
        return false;
#endif
    }

    inline bool enabled()
    {
        static const bool fast = available();
        return fast;
    }

#if defined(_MSC_VER) && defined(_M_X64)
    // Compile the plugin at the normal x64 baseline. Keep all wide instructions
    // in this function, entered only when both CPU and OS support AVX-512F.
    template<class Map>
    __declspec(noinline) bool contains(const Map& map, std::uint32_t id)
    {
        if (!map.entries) return false;
        const auto needle = _mm512_set1_epi32(static_cast<int>(id));
        const auto* end = map.entries + map.capacity;
        for (const auto* entry = map.entries; entry != end; ++entry) {
            if (!entry->next || !entry->value) continue;
            const auto* p = entry->value;
            auto n = *p++;
            while (n >= 16) {
                if (_mm512_cmpeq_epi32_mask(needle, _mm512_loadu_si512(p))) return true;
                p += 16;
                n -= 16;
            }
            // Mask both the memory access and the comparison. Inactive lanes
            // must neither read past the list nor turn a search for 0 into a hit.
            if (n) {
                const auto valid = static_cast<__mmask16>((1u << n) - 1);
                if (_mm512_mask_cmpeq_epi32_mask(valid, needle, _mm512_maskz_loadu_epi32(valid, p))) return true;
            }
        }
        return false;
    }
#endif
}
