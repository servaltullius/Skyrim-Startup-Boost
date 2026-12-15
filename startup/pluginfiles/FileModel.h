#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <optional>
#include <string_view>

namespace startup::suite::PluginFiles {
    // The first measured mapping lifecycle cost about 11 average reads.
    inline constexpr std::size_t warmupReads = 12;
    template<class C>
    bool plugin(const C* name) noexcept {
        if (!name) return false;
        const std::basic_string_view<C> path(name);
        if (path.size() < 5) return false;
        const auto end = path.substr(path.size()-4);
        auto lower = [](C c) { return c >= 'A' && c <= 'Z' ? c + ('a'-'A') : c; };
        const auto ext = lower(end[3]);
        return end[0] == '.' && lower(end[1]) == 'e' && lower(end[2]) == 's' &&
               (ext == 'm' || ext == 'p' || ext == 'l');
    }

    template<class C>
    bool binary(const C* mode) noexcept {
        if (!mode || mode[0] != 'r') return false;
        bool found = false;
        for (auto p = mode + 1; *p; ++p) {
            if (*p == 'b') found = true;
            else if (*p != 'S' && *p != 'R' && *p != 'N') return false;
        }
        return found;
    }

    struct Cursor {
        std::int64_t length{}, pos{};
        std::optional<std::int64_t> seek(std::int64_t offset, int origin) const noexcept {
            std::int64_t base{};
            switch (origin) {
                case SEEK_SET: break;
                case SEEK_CUR: base = pos; break;
                case SEEK_END: base = length; break;
                default: return {};
            }
            if (offset < -base || offset > INT64_MAX - base) return {};
            return base + offset;
        }
        std::optional<std::size_t> bytes(std::size_t width, std::size_t count) const noexcept {
            if (!width || !count || pos >= length) return 0;
            if (count > SIZE_MAX / width) return {};
            return std::min(width * count, static_cast<std::size_t>(length-pos));
        }
    };
}
