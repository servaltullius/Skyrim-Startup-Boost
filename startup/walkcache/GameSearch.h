#pragma once
#include "../oar/RefreshSite.h"

namespace startup::suite::LiveWalk {
    // Whether FindFirstFileA returns to the search object of the game at `back`. That function alone uses the
    // handle, on the same thread and through these two imports. The object closes it at its end.
    inline bool gameSearch(HMODULE game, std::uintptr_t back, const void* firstSlot, const void* nextSlot) {
        using Index = PluginImage::Index;
        // The length of the function, the end of its call of FindNextFileA and the digest of its code.
        struct Build { Index size, next; std::uint64_t digest; };
        constexpr Build builds[]{
            {0xa8, 0x90, 0x01780b5d01f99af9},  // 1.5.97
            {0x8d, 0x75, 0xc0158ce12113e6ce},  // 1.6.1170
            {0x8d, 0x75, 0x3dc908c1b7543d1c},  // 1.7.104
        };
        constexpr Index first = 0x29;  // The end of the call of FindFirstFileA.
        for (const auto& [size, next, digest] : builds) {
            const OarRefresh::Reader image{PluginImage::around(game, back - first, size)};
            const auto begin = image.code.begin;
            if (image.shape(begin, size, digest, {first, next}) &&
                image.base + image.relative(begin + first) == reinterpret_cast<std::uintptr_t>(firstSlot) &&
                image.base + image.relative(begin + next) == reinterpret_cast<std::uintptr_t>(nextSlot))
                return true;
        }
        return false;
    }
}
