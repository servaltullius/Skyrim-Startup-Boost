#pragma once
#include <array>
#include <cstdint>
#include <optional>

namespace startup::suite::DynamicCastCache {
    using Address = std::uintptr_t;
    struct Range {
        Address base{}, size{};
        bool contains(Address p, Address length = 1) const noexcept {
            return length <= size && p - base <= size - length;
        }
    };

    // Only zero-vfDelta pointer casts with image-owned descriptors qualify.
    // For those casts the vftable identifies the dynamic type AND subobject.
    struct Key {
        std::uint32_t table, source, target;
        bool operator==(const Key&) const = default;
    };

    constexpr bool fixedLayout(std::uint32_t signature, std::uint32_t ctorOffset,
                               std::uint32_t hierarchyFlags) noexcept {
        // The original runtime decides ambiguity, including null results.
        // Only non-virtual hierarchies have fixed subobject displacements.
        constexpr auto multiple = 1u, ambiguous = 4u;
        return signature == 1 && !ctorOffset && !(hierarchyFlags & ~(multiple | ambiguous));
    }

    // Entries never retain an object's address. A failed pointer cast is
    // distinct from a successful cast returning the input itself.
    struct Entry {
        Key key{};
        std::int32_t adjustment{};
        static constexpr std::int32_t absent = INT32_MIN;
        Address apply(Address object) const noexcept {
            return adjustment == absent ? 0 : object + static_cast<Address>(adjustment);
        }
    };

    template<std::size_t Buckets = 2048>
    class Table {
        static_assert(Buckets && !(Buckets & (Buckets - 1)));
        struct Bucket { Entry first, second; };
        std::array<Bucket, Buckets> buckets{};
        Bucket& bucket(Key key) noexcept {
            const auto mix = (key.table * 2654435761u) ^ (key.source * 2246822519u)
                           ^ (key.target * 3266489917u);
            return buckets[(mix ^ (mix >> 16)) & (Buckets - 1)];
        }
    public:
        std::optional<Entry> find(Key key) noexcept {
            auto& b = bucket(key);
            if (key.table && b.first.key == key) return b.first;
            if (key.table && b.second.key == key) return b.second;
            return {};
        }
        bool insert(Key key, Address object, Address result) noexcept {
            if (!object || !key.table || !key.source || !key.target) return false;
            if (result && (result < object ? object - result : result - object) > INT32_MAX) return false;
            const auto delta = result ? static_cast<std::int32_t>(result - object) : Entry::absent;
            auto& b = bucket(key);
            if (b.first.key != key) b.second = b.first;
            b.first = Entry{key, delta};
            return true;
        }
    };
}
