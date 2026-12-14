#pragma once

#include <array>
#include <cstdint>
#include <type_traits>

namespace FastCRC
{
    // Reflected IEEE CRC-32, starting at 0, no final complement. Skyrim hashes
    // the little-endian representation of the key, including zero bytes.
    consteval auto makeSlices()
    {
        std::array<std::array<std::uint32_t, 256>, 8> result{};
        for (std::uint32_t byte = 0; byte < 256; ++byte) {
            auto value = byte;
            for (auto& slice : result) {
                for (int bit = 0; bit < 8; ++bit) {
                    value = (value >> 1) ^ ((value & 1) ? 0xEDB88320u : 0u);
                }
                slice[byte] = value;
            }
        }
        return result;
    }

    alignas(64) inline constexpr auto slices = makeSlices();

    // Each table contains the contribution of one byte followed by N zero
    // bytes. Linearity allows completely independent loads for a fixed size.
    template <std::size_t N>
    constexpr std::uint32_t four(std::uint32_t key) noexcept
    {
        return (slices[N + 3][key & 255] ^ slices[N + 2][(key >> 8) & 255]) ^
               (slices[N + 1][(key >> 16) & 255] ^ slices[N][key >> 24]);
    }

    template <typename Key>
    constexpr std::uint32_t hash(Key key) noexcept
    {
        static_assert(std::is_same_v<Key, std::uint32_t> || std::is_same_v<Key, std::uint64_t>);
        if constexpr (sizeof(Key) == 4) {
            return four<0>(key);
        } else {
            return four<4>(static_cast<std::uint32_t>(key)) ^ four<0>(static_cast<std::uint32_t>(key >> 32));
        }
    }

    // Both original Win64 leaves store through RCX and leave the same CRC in EAX.
    template <typename Key>
    using Function = std::uint32_t (*)(std::uint32_t*, Key);

    template <typename Key>
    std::uint32_t compute(std::uint32_t* out, Key key) noexcept
    {
        return *out = hash(key);
    }
}
