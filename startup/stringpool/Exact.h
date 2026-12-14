#pragma once

#include <cstdint>
#include <cstring>

namespace startup::strings {
enum class Mode : unsigned { disabled, audit, fast };

constexpr Mode choose(bool audit, bool fast) noexcept
{
    if (audit == fast) return Mode::disabled;
    return audit ? Mode::audit : Mode::fast;
}

struct Counts {
    std::uint64_t examined{}, differences{}, found{}, traversed{};
    void add(const Counts& part) noexcept
    {
        examined += part.examined;
        differences += part.differences;
        found += part.found;
        traversed += part.traversed;
    }
};

// Caller owns the same stripe lock for the head, the chain and the count record.
// The first non-wide match wins. No cached pointers survive the call.
template<class Node, class MapLookup>
inline Node* select(Mode mode, Node* head, std::uint32_t wide, const char* text,
                    Counts& stats, MapLookup fromMap)
{
    if (mode == Mode::disabled) return fromMap();
    Node* match = nullptr;
    ++stats.examined;
    for (auto* e = head; e; e = e->next) {
        ++stats.traversed;
        if (!(e->flags & wide) && std::strcmp(e->text, text) == 0) {
            match = e;
            ++stats.found;
            break;
        }
    }
    if (mode == Mode::audit) {
        Node* baseline = fromMap();
        if (baseline != match) ++stats.differences;
        return baseline;
    }
    return match;
}
} // namespace startup::strings
