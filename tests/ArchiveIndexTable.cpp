// SPDX-License-Identifier: MIT
// Bounds, unsupported archive fallbacks and immutable concurrent lookups.
#include "DirectoryView.h"
#include <atomic>
#include <cstdlib>
#include <iostream>
#include <thread>

using namespace startup::bsa_index;
namespace {
using Buffer = std::vector<std::byte>;
void require(bool v) { if (!v) std::abort(); }

template<class T>
void put(Buffer& b, std::size_t i, T value) {
    require(i + sizeof value <= b.size());
    std::memcpy(b.data() + i, &value, sizeof value);
}

Buffer simple() {
    Buffer b(188);
    std::memcpy(b.data(), "BSA\0", 4);
    put(b, 4, 105u); put(b, 8, 36u); put(b, 12, 7u);
    put(b, 16, 2u); put(b, 20, 3u);
    put(b, 24, 4u); put(b, 28, 8u);
    put(b, 36, 51ull); put(b, 44, 2u);
    put(b, 60, 31ull); put(b, 68, 1u);
    std::memcpy(b.data()+84, "\2a\0", 3);
    put(b, 87, 20ull); put(b, 95, 0x80000004u); put(b, 99, 150u);
    put(b, 103, 12ull); put(b, 111, 0x40000002u); put(b, 115, 154u);
    std::memcpy(b.data()+119, "\2b\0", 3);
    put(b, 122, 14ull); put(b, 130, 6u); put(b, 134, 156u);
    std::memcpy(b.data()+138, "x\0y\0z\0zz", 8);
    return b;
}

template<class T>
void invalid(std::size_t pos, T value) {
    auto b = simple();
    put(b, pos, value);
    require(!View::open(b));
}
}

int main() {
    const auto b = simple();
    auto view = View::open(b);
    require(view && view->count() == 3 && view->directories().size() == 2);
    View next(std::move(*view));
    require(next.directories()[0].first.name() == "b");
    require(next.directories()[1].second[0].first.name() == "y");
    require(!next.lookup(31, 20) && !next.lookup(10, 12));
    require(next.lookup(51, 20)->compressed() && next.lookup(51, 20)->size() == 4);
    require(!next.lookup(51, 12)->compressed() && next.lookup(51, 12)->size() == 2);
    for (std::size_t n = 0; n < 162; ++n) require(!View::open(Bytes(b).first(n)));
    invalid(0, 0u); invalid(4, 104u); invalid(8, 40u); invalid(12, 1u);
    invalid(12, 0x107u); invalid(12, 0x47u); invalid(12, 0x207u);
    for (auto at : {16u, 20u, 24u, 28u, 44u, 68u, 99u, 115u, 134u}) invalid(at, 0xffffffffu);
    invalid(36, 31ull); invalid(87, 12ull);
    for (auto at : {84u, 119u, 138u, 140u, 142u}) invalid(at, std::byte{});
    invalid(86, std::byte{1}); invalid(121, std::byte{1});
    invalid(143, std::byte{1}); invalid(95, 3u);
    invalid(99, 0x80000096u); invalid(99, 145u); invalid(134, 183u);
    auto toggled = simple();
    put(toggled, 12, 3u);
    require(!View::open(toggled)); // second file becomes a short compressed stream
    put(toggled, 111, 0x40000004u);
    const auto inverse = View::open(toggled);
    require(inverse && !inverse->lookup(51,20)->compressed() && inverse->lookup(51,12)->compressed());
    std::atomic<unsigned> checks{};
    std::vector<std::jthread> readers;
    for (int t=0; t<6; ++t) readers.emplace_back([&] {
        for (int i=0; i<100000; ++i) {
            const auto* value = next.lookup(51, (i%2) ? 20 : 12);
            require(value && value->offset == ((i%2) ? 150u : 154u));
            ++checks;
        }
    });
    readers.clear();
    require(checks.load() == 600000);
    std::cout << "table checks passed, concurrent reads " << checks.load() << '\n';
}
