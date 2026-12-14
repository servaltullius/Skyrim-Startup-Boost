#include "CRC.h"
#include "Guard.h"

#include <bit>
#include <cstdlib>
#include <iostream>
#include <random>

namespace
{
    void check(bool ok, int line)
    {
        if (!ok) {
            std::cerr << "FAIL at line " << line << '\n';
            std::exit(1);
        }
    }
#define CHECK(expr) check((expr), __LINE__)

    // Independent bit-serial reference without lookup tables.
    template <class Key>
    std::uint32_t reference(Key key)
    {
        std::uint32_t crc = 0;
        for (std::size_t i = 0; i < sizeof(Key) * 8; ++i) {
            const bool low = ((crc ^ key) & 1) != 0;
            crc >>= 1;
            if (low) {
                crc ^= 0xEDB88320u;
            }
            key >>= 1;
        }
        return crc;
    }

    template <class Key>
    void exercise()
    {
        std::size_t count = 0;
        const auto verify = [&](Key key) {
            const auto expected = reference(key);
            std::uint32_t output[3] = { 0xCAFEBABE, ~expected, 0xDEADBEEF };
            CHECK(FastCRC::compute(&output[1], key) == expected);
            CHECK(output[1] == expected && output[0] == 0xCAFEBABE && output[2] == 0xDEADBEEF);
            ++count;
        };
        verify(0);
        verify(~Key{ 0 });
        for (std::size_t pos = 0; pos < sizeof(Key); ++pos) {
            for (Key byte = 0; byte < 256; ++byte) {
                verify(byte << (pos * 8));
            }
        }
        std::mt19937_64 random(1170);
        for (int i = 0; i < 1000000; ++i) {
            verify(static_cast<Key>(random()));
        }
        std::cout << sizeof(Key) << "-byte keys: " << count << " passed\n";
    }

    void guards()
    {
        using namespace FastCRC;
        constexpr auto start = 0x140CC83E0ull;
        auto first = std::bit_cast<std::array<std::uint8_t, 8>>(originalEntry);
        Target fake{ 1, 0x1000, first.size(), fingerprint(first) };
        CHECK(matches(fake, 0x1000, first));
        CHECK(!matches(fake, 0x1010, first));
        CHECK(!matches(fake, 0x1000, std::span(first).first(7)));
        std::array<std::uint8_t, 110> body{};
        std::memcpy(body.data(), first.data(), first.size());
        const Target full{ 2, 0x2000, body.size(), fingerprint(body) };
        CHECK(matches(full, full.rva, body));
        for (auto& byte : body) {
            byte ^= 1;
            CHECK(!matches(full, full.rva, body));
            byte ^= 1;
        }
        constexpr std::array<std::uint8_t, 5> hello{ 'h', 'e', 'l', 'l', 'o' };
        CHECK(fingerprint(hello) == 0xA430D84680AABD0Bull);
        first[0] = 0xE9;
        CHECK(!matches(fake, 0x1000, first));
        CHECK(!matches(key32, key32.rva, first));
        CHECK(!branch(start + 1, start));
        CHECK(!branch(start, start + 5 + 0x80000000ull));
        CHECK(!branch(start, start + 5 - 0x80000001ull));
        for (auto disp : { INT32_MIN, -1, 0, 1, INT32_MAX }) {
            auto jump = branch(start, start + 5 + disp);
            CHECK(jump && (*jump & 255) == 0xE9);
            CHECK(static_cast<std::int32_t>(*jump >> 8) == disp);
            CHECK((*jump >> 40) == (originalEntry >> 40));
        }
        std::cout << "Entry and range guards passed\n";
    }
}

int main()
{
    exercise<std::uint32_t>();
    exercise<std::uint64_t>();
    guards();
}
