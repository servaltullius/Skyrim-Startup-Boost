#pragma once

#include <array>
#include <cstdint>
#include <string_view>
#include <unordered_map>

namespace startup::suite::KidQueries {
    // KID appends new keywords after assigning their editor ID. Its reverse
    // search rejects unequal lengths before doing the native string comparison.
    template<class Array>
    class Candidates {
        const Array* owner{};
        const void* storage{};
        std::size_t indexed{};
        std::unordered_map<std::size_t, Array> buckets;
        Array empty;

    public:
        const Array* select(const Array& source, std::string_view name) {
            if (owner != &source || storage != source.data() || source.size() < indexed) {
                storage = source.data();
                buckets.clear();
                indexed = 0;
                owner = &source;
            }
            for (; indexed < source.size(); ++indexed) {
                auto* keyword = source[static_cast<decltype(source.size())>(indexed)];
                if (!keyword) return nullptr;
                buckets[keyword->formEditorID.length()].push_back(keyword);
            }
            const auto found = buckets.find(name.size());
            return found == buckets.end() ? &empty : &found->second;
        }
    };

    // A negative result has no path side effects. Keep it only while the
    // original outer search is running, never across graph changes.
    class Misses {
        struct Entry { const void* node{}; std::uint64_t generation{}; };
        std::array<Entry, 4096> entries{};
        std::uint64_t generation{};
        const void* target{};
        const void* path{};

        Entry& slot(const void* node) {
            const auto key = reinterpret_cast<std::uintptr_t>(node);
            return entries[((key >> 4) ^ (key >> 16)) % entries.size()];
        }
    public:
        void begin(const void* destination, const void* output) {
            if (++generation == 0) { entries = {}; generation = 1; }
            target = destination;
            path = output;
        }
        bool same(const void* destination, const void* output) const {
            return target == destination && path == output;
        }
        bool known(const void* node) {
            const auto& entry = slot(node);
            return node && entry.generation == generation && entry.node == node;
        }
        void remember(const void* node) { slot(node) = {node, generation}; }
    };
}
