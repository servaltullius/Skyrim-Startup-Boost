#pragma once

#include <cstdint>
#include <cstring>
#include <limits>
#include <optional>
#include <span>

namespace FastCRC
{
    struct Target
    {
        std::uint64_t id;
        std::uintptr_t rva;
        std::size_t size;
        std::uint64_t fingerprint;
    };

    // AE 1.6.1170.0 only. Include the entire body through RET in the fingerprint.
    inline constexpr Target key32{ 68220, 0xCC83E0, 110, 0xA09BF709C881BD04ull };
    inline constexpr Target key64{ 68221, 0xCC8460, 198, 0xA247CDF5BDAB74A8ull };
    inline constexpr std::uint64_t originalEntry = 0xC2B60F08245C8948ull;

    inline std::uint64_t fingerprint(std::span<const std::uint8_t> bytes) noexcept
    {
        std::uint64_t value = 14695981039346656037ull;
        for (const auto b : bytes) {
            value = (value ^ b) * 1099511628211ull;
        }
        return value;
    }

    inline bool matches(const Target& target, std::uintptr_t rva,
                        std::span<const std::uint8_t> code) noexcept
    {
        if (rva != target.rva || code.size() != target.size || code.size() < 8 || (rva & 7)) {
            return false;
        }
        std::uint64_t entry;
        std::memcpy(&entry, code.data(), sizeof(entry));
        return entry == originalEntry && fingerprint(code) == target.fingerprint;
    }

    // Only replace the first, five-byte instruction. Preserve bytes 5..7
    // for callers that already executed the original prologue.
    inline std::optional<std::uint64_t> branch(std::uintptr_t entry, std::uintptr_t relay) noexcept
    {
        if (entry & 7) {
            return std::nullopt;
        }
        const auto delta = static_cast<std::int64_t>(relay) - static_cast<std::int64_t>(entry + 5);
        if (delta < std::numeric_limits<std::int32_t>::min() ||
            delta > std::numeric_limits<std::int32_t>::max()) {
            return std::nullopt;
        }
        return (originalEntry & 0xFFFFFF0000000000ull) |
               (std::uint64_t{ static_cast<std::uint32_t>(delta) } << 8) | 0xE9;
    }
}
