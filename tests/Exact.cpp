#include "../startup/stringpool/Exact.h"

#include <cassert>
#include <string>

struct Node {
    std::uint32_t flags;
    const char* text;
    Node* next;
};

int main()
{
    using namespace startup::strings;
    static_assert(choose(true, true) == Mode::disabled);
    static_assert(choose(false, false) == Mode::disabled);
    static_assert(choose(true, false) == Mode::audit);
    static_assert(choose(false, true) == Mode::fast);

    constexpr unsigned wide = 1u << 14;
    Node a{0, "TeSt", nullptr};
    Node b{0, "Tes", &a};
    Node c{0, "test", &b};
    Node d{0, "TeSt", &c};
    Node w{wide, nullptr, &d};
    unsigned calls{};
    Counts counts;
    auto baseline = [&]() { ++calls; return &a; };
    assert(select(Mode::disabled, &w, wide, "TeSt", counts, baseline) == &a);
    assert(calls == 1 && !counts.examined && !counts.traversed);
    assert(select(Mode::audit, &w, wide, "TeSt", counts, baseline) == &a);
    assert(calls == 2 && counts.differences == 1 && counts.traversed == 2);
    assert(select(Mode::audit, &c, wide, "TeSt", counts, baseline) == &a);
    assert(calls == 3 && counts.differences == 1 && counts.traversed == 5);
    assert(select(Mode::fast, &w, wide, "TeSt", counts, baseline) == &d);
    assert(select(Mode::fast, &w, wide, "test", counts, baseline) == &c);
    assert(select(Mode::fast, &w, wide, "Tes", counts, baseline) == &b);
    assert(!select(Mode::fast, &w, wide, "TeSts", counts, baseline));
    assert(!select(Mode::fast, &w, wide, "Te", counts, baseline));
    assert(!select(Mode::fast, a.next, wide, "", counts, baseline));
    assert(counts.found == 5 && counts.examined == 8);
    std::string longKey(90000, 'T');
    Node e{0, longKey.c_str(), &b};
    assert(select(Mode::fast, &e, wide, longKey.c_str(), counts, baseline) == &e);
    assert(calls == 3);
    Counts both;
    both.add(counts);
    both.add(counts);
    assert(both.differences == 2 && both.found == 12 && both.examined == 18 &&
           both.traversed == 2 * counts.traversed);
}
