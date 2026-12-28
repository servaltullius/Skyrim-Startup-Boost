#pragma once
#include "ImageKey.h"

namespace startup::suite::StreamCeiling {
    // The builds of StreamCeilingFix.dll whose streams a test compared with those of the C runtime.
    inline constexpr ImageKey builds[]{
        {0x6ae31431, 0xf000, 0x4a3038e757a157d5},  // 1.0.1
        {0x6af38823, 0x10000, 0xdc1b385188913255}  // 1.0.2
    };

    // Whether a build of the list holds this function. The file name would also admit a build that nobody tested.
    inline bool holds(const void* function, std::span<const ImageKey> list) {
        HMODULE module{};
        return GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                                  static_cast<LPCWSTR>(function), &module) &&
               ImageKey::ofFunctions(module).in(list);
    }
    inline bool tested(const void* function) { return holds(function, builds); }
}
