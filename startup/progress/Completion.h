#pragma once
#include <array>
#include <cstdint>
#include <atomic>

namespace startup::suite::FclCompletion {
    constexpr std::array<std::uint8_t,7> addDelay{0x48,0x81,0xc3,0x00,0x46,0xc3,0x23};
    // Which of FCL's clock reads this is: the start of the closing delay, the
    // delay loop, or the first read after the progress thread was joined.
    enum class Read { other, delay, poll, joined };
    struct Completion {
        std::atomic_uint skipped{}, polls{}, joined{}, kept{};
        bool audit{};  // Leave the delay in place. Everything else stays the same.
        // Only the clock value in the progress thread's private deadline.
        // FCL still owns every window, message, thread and join.
        void sample(Read site, std::int64_t& ns, bool owner, bool stopped,
                    bool cleared, const std::array<std::uint8_t,7>& code) noexcept {
            if (!stopped) return;
            if (site==Read::joined && cleared) {
                ++joined;
            } else if (owner && site==Read::poll) {
                ++polls;
            } else if (owner && site==Read::delay && ns>=600000000 && code==addDelay) {
                if (audit) {
                    ++kept;
                    return;
                }
                ns-=600000000;
                ++skipped;
            }
        }
    };
}
