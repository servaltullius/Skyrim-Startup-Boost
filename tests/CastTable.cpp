#include "../startup/cast/CastTable.h"
#include <cstdio>
#include <cstdlib>
#include <memory>

namespace {
    using namespace startup::suite::DynamicCastCache;
    void check(bool value) {
        if (!value) std::abort();
    }

    struct Left { virtual ~Left() = default; int l{}; };
    struct Right { virtual ~Right() = default; int r{}; };
    struct Both : Left, Right {};
    struct Derived : Both { int z{}; };
    struct Branch : Left {};
    struct Repeated : Both, Branch {};

    template<class T, class U>
    void compare(Table<>& table, Key key, T* first, T* second) {
        auto* original = dynamic_cast<U*>(first);
        check(table.insert(key, reinterpret_cast<Address>(first), reinterpret_cast<Address>(original)));
        auto found = table.find(key);
        check(found && found->apply(reinterpret_cast<Address>(second)) ==
                       reinterpret_cast<Address>(dynamic_cast<U*>(second)));
    }

    void testCasts() {
        Table<> table;
        Both x;
        auto y = std::make_unique<Both>();
        compare<Left, Right>(table, {1,2,3}, &x, y.get());
        compare<Right, Left>(table, {4,3,2}, y.get(), &x);
        compare<Right, Both>(table, {4,3,5}, &x, y.get());
        compare<Left, Both>(table, {1,2,5}, y.get(), &x);
        compare<Left, Derived>(table, {1,2,6}, &x, y.get());
        Derived z;
        auto w = std::make_unique<Derived>();
        compare<Left, Derived>(table, {7,2,6}, &z, w.get());
        Repeated first, second;
        compare<Right, Left>(table, {8,3,2}, &first, &second);
        compare<Branch, Left>(table, {9,4,2}, &first, &second);
        check(!table.find({7,3,6}) && !table.find({7,2,5}) && !table.find({1,3,6}));
    }
}

int main() {
    testCasts();
    Table<1> collisions;
    check(!collisions.find({}) && !collisions.insert({1,0,3}, 1, 2));
    check(!collisions.insert({1,2,3}, 1, Address{1} << 34));
    check(!collisions.insert({1,2,3}, Address{1} << 34, 1));
    check(collisions.insert({1,2,3}, 100, 0));
    check(collisions.insert({2,2,3}, 100, 100));
    check(collisions.find({1,2,3})->apply(200) == 0);
    check(collisions.find({2,2,3})->apply(200) == 200);
    check(collisions.insert({3,2,3}, 100, 92));
    check(!collisions.find({1,2,3}) && collisions.find({3,2,3})->apply(200) == 192);
    check(fixedLayout(1,0,0) && fixedLayout(1,0,1));
    check(fixedLayout(1,0,5) && !fixedLayout(1,0,7) && !fixedLayout(1,0,8));
    check(!fixedLayout(0,0,0) && !fixedLayout(1,4,0) && !fixedLayout(1,0,2) && !fixedLayout(1,0,3));
    constexpr Range image{100, 40};
    check(image.contains(100,40) && image.contains(139) && !image.contains(99));
    check(!image.contains(140) && !image.contains(101,40) && !image.contains(100,41));
    std::puts("PASS multiple inheritance, adjusted pointers, failed casts, collisions, RTTI guards, ranges");
}
