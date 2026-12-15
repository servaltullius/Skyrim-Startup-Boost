#pragma once
#include "../ordered/Order.h"
#include <span>
#include <string>
#include <string_view>
#include <utility>

namespace startup::suite::kidtrial {
    // Only specialize printable ASCII with at most one meshes prefix. Mixed
    // slash runs are two regex matches, not one. All other cases stay native.
    template<class Lower>
    bool sanitize(std::string_view input, std::string& out, Lower lower) {
        out.clear();
        char last{};
        for (unsigned char c : input) {
            if (c < 32 || c > 126) return false;
            const auto value = lower(c);
            if (value != (c >= 'A' && c <= 'Z' ? c + 32 : c)) return false;
            if (c == '/' || c == '\\') {
                if (last != c && !out.empty()) out += '\\';
            } else out += static_cast<char>(value);
            last = static_cast<char>(c);
        }
        const auto prefix = out.find("meshes\\");
        if (prefix != out.npos) {
            if ((prefix && out[prefix - 1] == ' ') || out.find("meshes\\", prefix + 7) != out.npos)
                return false;
            out.erase(0, prefix + 7);
        }
        return true;
    }

    // KID's dense map stores a string_view and the keyword at +16. Index
    // addresses, not keywords: the native loop must see the first matching row.
    struct Row { std::string_view name; const void* keyword; };
    static_assert(sizeof(Row) == 24 && offsetof(Row, keyword) == 16);
    class Search {
        ordered::FirstSubstring<const Row*> index;
        const Row *begin{}, *end{};
    public:
        const Row* select(const Row* first, const Row* last, std::string_view word,
                          std::uint64_t& probes) {
            if (word.size() < 3 || first == last) return first;
            if (begin != first || end != last) {
                index = {};
                begin = first;
                end = last;
                std::vector<std::pair<std::string_view,const Row*>> table;
                for (auto row = first; row != last; ++row) table.emplace_back(row->name, row);
                if (!index.build(table)) return first;
            }
            const auto hit = index.first(word, probes);
            if (!hit) return first;
            return *hit ? *hit : last;
        }
        bool ready() const { return index.ready(); }
    };

    struct Validation {
        std::uint64_t different{};
        bool failed{};
        template<class T>
        void compare(const T& predicted, const T& native) {
            if (predicted != native) { ++different; failed = true; }
        }
    };
}
