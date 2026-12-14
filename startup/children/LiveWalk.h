#pragma once
#include <cstdint>
#include <vector>

namespace childwalk {
enum class Result { absent, present, changed };

// In a BSSimpleList the first node is embedded. Prepending moves the old
// head's item into a new node immediately following that embedded head.
// Keep the expected order of those heap nodes from oldest to newest.
// The hints are never authoritative. Under the list lock every address must
// be reachable from the preceding live link before the node may be read.
template<class Node>
class Order {
    std::vector<const Node*> tail;
public:
    void reserve(std::size_t capacity) { tail.reserve(capacity); }
    std::size_t length() const noexcept { return tail.size()+1; }
    bool room() const noexcept { return tail.size()<tail.capacity(); }
    void prepend(const Node* moved) { tail.push_back(moved); }

    // Using the predicted address after the equality check allows independent
    // loads to overlap. Test the live item, not a remembered copy of it.
    [[nodiscard]] Result search(const Node* head, std::uint32_t id) const noexcept {
        if (!head) return Result::changed;
        if (head->item.native_handle()==id) return Result::present;
        const Node* next=head->next;
        const auto* hint=tail.data();
        auto left=tail.size();
        while (left) {
            auto* candidate=hint[--left];
            if (!candidate || next!=candidate) return Result::changed;
            if (candidate->item.native_handle()==id) return Result::present;
            next=candidate->next;
        }
        return next ? Result::changed : Result::absent;
    }
};
}
