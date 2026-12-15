#pragma once

#include <array>
#include <cstdint>
#include <limits>
#include <span>

namespace startup::suite::SourceLists {
    // Only a negative result can skip a scan. Collisions and saturation
    // merely send more requests back to the engine (including sampled hits).
    template<class List, unsigned Bits = 20>
    class MissFilter {
        static_assert(Bits >= 7 && Bits <= 32);
        std::array<std::uint64_t, 1ull << (Bits - 6)> words{};
        std::size_t indexed{};

        static std::uint64_t mix(std::uint64_t h, const void* file) noexcept {
            h ^= reinterpret_cast<std::uintptr_t>(file);
            h *= 0x9E3779B185EBCA87ull;
            return h ^ (h >> 29);
        }

        static std::uint64_t key(const List& list, const void* extra) noexcept {
            auto h = std::uint64_t{1};
            for (std::size_t i = 0; i < list.size(); ++i) h = mix(h, list.data()[i]);
            return extra ? mix(h, extra) : h;
        }

        static std::size_t word(std::uint64_t h) noexcept { return h >> (64 - Bits + 6); }
        static std::uint64_t mask(std::uint64_t h) noexcept {
            return (1ull << (h & 63)) | (1ull << ((h >> 12) & 63)) | (1ull << ((h >> 24) & 63));
        }

    public:
        // The engine and LoadAccel intern immutable lists. The array may
        // reallocate. Keep no references across calls and consume its tail.
        bool sync(std::span<List* const> table) noexcept {
            if (table.size() < indexed) return false;
            for (; indexed < table.size(); ++indexed) {
                const auto* list = table[indexed];
                if (!list || (list->size() && !list->data())) return false;
                const auto h = key(*list, nullptr);
                words[word(h)] |= mask(h);
            }
            return true;
        }

        bool absent(const List& list, const void* file) const noexcept {
            if (!file || !list.data() || !list.size() ||
                list.size() >= std::numeric_limits<std::uint32_t>::max()) return false;
            for (std::size_t i = 0; i < list.size(); ++i)
                if (list.data()[i] == file) return false;
            const auto h = key(list, file);
            return (words[word(h)] & mask(h)) != mask(h);
        }

        static bool matches(const List* result, const List& list, const void* file) noexcept {
            if (!result || !result->data() || result->size() != list.size() + 1 ||
                result->data()[list.size()] != file) return false;
            for (std::size_t i = 0; i < list.size(); ++i)
                if (list.data()[i] != result->data()[i]) return false;
            return true;
        }
    };
}
