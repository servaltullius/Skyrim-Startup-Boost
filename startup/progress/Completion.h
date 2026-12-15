#pragma once
#include <array>
#include <cstdint>
#include <atomic>

namespace startup::suite::FclCompletion {
    constexpr std::array<std::uint8_t,7> addDelay{0x48,0x81,0xc3,0x00,0x46,0xc3,0x23};
    struct Completion {
        std::atomic_uint skipped{}, polls{}, joined{};
        // Only the clock value in the progress thread's private deadline.
        // FCL still owns every window, message, thread and join.
        void sample(std::uintptr_t site, std::int64_t& ns, bool owner, bool stopped,
                    bool cleared, const std::array<std::uint8_t,7>& code) noexcept {
            if (!stopped) return;
            if (site==0x332e5 && cleared) {
                ++joined;
            } else if (owner && site==0x2e069) {
                ++polls;
            } else if (owner && site==0x2e04f && ns>=600000000 && code==addDelay) {
                ns-=600000000;
                ++skipped;
            }
        }
    };
}
