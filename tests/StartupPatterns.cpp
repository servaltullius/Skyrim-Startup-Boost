#include "../startup/kid/StartupPatterns.h"
#include <cassert>
#include <iostream>
#include <random>
#include <string>

using namespace Startup;
static std::string norm(std::string s)
{
    for (auto& c : s) c = static_cast<char>(fold(static_cast<unsigned char>(c)));
    return s;
}
int main()
{
    Candidates c(193);
    c.mark(0); c.mark(64); c.mark(191);
    std::vector<std::size_t> trace;
    c.ordered([&](auto i) {
        trace.push_back(i);
        c.mark(0);
        if (i == 0) { c.mark(63); c.mark(1); }
        if (i == 63) { c.mark(50); c.mark(127); c.mark(192); }
        if (i == 127) { c.mark(128); c.mark(126); }
    });
    assert((trace == std::vector<std::size_t>{0,1,63,64,127,128,191,192}));

    std::mt19937 rng(1170);
    auto sample = [&](unsigned n) {
        std::string s;
        std::string chars = "abcABCdeF_.-\\0123\xED\x95\x9C";
        while (n--) s.push_back(chars[rng() % chars.size()]);
        return s;
    };
    std::size_t checks = 0;
    for (int trial = 0; trial < 60; ++trial) {
        Patterns p;
        std::vector<std::string> pats{"a", "BA", "abc", "Dabc", "BC", "abc", "BcD", "d"};
        for (int i = 0; i < 180; ++i) pats.push_back(sample(1 + rng() % 10));
        for (std::size_t i = 0; i < pats.size(); ++i) p.add(pats[i], i);
        p.build();
        for (int j = 0; j < 100; ++j) {
            Candidates mask(pats.size()), other(pats.size());
            const auto a = j == 0 ? std::string("DabcD") : sample(rng() % 80);
            const auto b = sample(rng() % 80);
            p.scan(a, mask);
            p.scan(b, other);
            mask.merge(other);
            std::vector<bool> matched(pats.size());
            mask.ordered([&](auto i){ matched.at(i) = true; });
            auto aa = norm(a), bb = norm(b);
            for (std::size_t i = 0; i < pats.size(); ++i) {
                auto s = norm(pats[i]);
                assert(matched[i] == (aa.contains(s) || bb.contains(s)));
                ++checks;
            }
        }
    }
    std::cout << "PASS ordered wakeups and " << checks << " pattern decisions\n";
}
