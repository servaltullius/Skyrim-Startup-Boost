#pragma once
#include <array>
#include <cstdint>
#include <string_view>
#include <vector>
#include <unordered_map>

namespace startup::rules {
// Memoize completed negative subtrees within ONE directed reachability query.
// No entry is valid across insertions or subsequent source/destination pairs.
// A direct-mapped collision only loses a hit.
template<std::size_t Slots=4096>
class Reach {
    static_assert(Slots && (Slots & (Slots-1))==0);
    struct Entry { const void* key{}; std::uint64_t stamp{}; };
    std::array<Entry, Slots> table{};
    std::uint64_t stamp{};
    template<class Node, class Path>
    bool visit(const Node* from, Node* target, Path& out) {
        if (from->dependencies.empty()) return false;
        ++nodes;
        auto key=reinterpret_cast<std::uintptr_t>(from);
        auto& e=table[((key>>4)^(key>>16))&(Slots-1)];
        if (e.stamp==stamp && e.key==from) { ++hits; return false; }
        if (from->dependencies.contains(target)) {
            out.push(target->value);
            out.push(from->value);
            return true;
        }
        for (auto* child : from->dependencies) {
            if (visit(child,target,out)) {
                out.push(from->value);
                return true;
            }
        }
        e = { from,stamp };
        return false;
    }
public:
    std::uint64_t hits{}, nodes{};
    template<class Node, class Path>
    bool search(const Node* from, Node* target, Path& out) {
        if (++stamp == 0) { table={}; stamp=1; }
        return visit(from,target,out);
    }
};

// The source tests length before invoking its locale-specific comparer.
// Keep the identical comparer and reverse order. Only length rejects a row.
template<class Pointer>
class ByLength {
    const void* owner{};
    std::size_t size{};
    std::unordered_map<std::size_t,std::vector<Pointer>> bins;
public:
    std::uint64_t all{}, tried{}, rebuilt{};
    template<class Entries>
    Pointer find(const Entries& src, std::string_view key) {
        if (owner != &src || size > src.size()) {
            bins.clear(); size=0; owner=&src; ++rebuilt;
        }
        for (;size<src.size(); ++size) {
            const auto* item=src[size];
            bins[item->formEditorID.length()].push_back(src[size]);
        }
        all+=size;
        const auto hit=bins.find(key.size());
        if (hit==bins.end()) return nullptr;
        for (auto p=hit->second.rbegin(); p!=hit->second.rend(); ++p) {
            ++tried;
            if ((*p)->formEditorID == key) return *p;
        }
        return nullptr;
    }
};
} // namespace startup::rules
