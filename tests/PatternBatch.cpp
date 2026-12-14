#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <Windows.h>
#include <Shlwapi.h>
#include "../startup/patterns/Batch.h"
#include <array>
#include <cassert>
#include <iostream>
#include <string>
#include <stdexcept>
#pragma comment(lib, "Shlwapi.lib")

int main() {
    using startup::patterns::classify;
    auto reject = [](std::size_t i) {return (i % 7) == 4;};
    for (std::size_t n : {0, 1, 127, 128, 129, 257, 4097, 96139}) {
        std::vector<std::atomic<unsigned>> seen(n);
        auto result = classify(n, [&](std::size_t i) {
            seen.at(i).fetch_add(1);
            return reject(i);
        }, 12);
        assert(result.ready(n) == (n != 0));
        for (std::size_t i=0;i<n;++i) {
            assert(seen.at(i).load() == 1);
            assert((result.flags.at(i)!=0) == reject(i));
        }
    }
    assert(!classify(34,reject,0).ready(34));
    assert(classify(4700,reject,1).workers==1);
    auto failed=classify(10003,[](std::size_t i) {
        if (i == 260) throw std::runtime_error("no result");
        return true;
    });
    assert(!failed.ready(10003) && failed.flags.empty());
    const std::array names{L"a.nif", L"b.NIF", L"아무개\\한 글.nif", L"ä", L"¥", L"Eẞ.t", L"a.b.md", L"a", L"a;b", L""};
    const std::array globs{L"*.nif", L"*.*", L"?.NIF", L"*글.nif", L"*b;*.md", L"?", L".*", L"*.t", L"b.*", L""};
    const auto test = [&](std::size_t i) {
        return PathMatchSpecW(names[i % names.size()], globs[i / names.size() % globs.size()]) != FALSE;
    };
    auto match = classify(93013,test);
    assert(match.ready(93013));
    for (std::size_t i=0; i<match.flags.size(); ++i)
        assert(test(i) == (match.flags.at(i)!=0));
    std::cout << "classification and cancellation passed, " << match.flags.size()
              << " Windows glob checks, " << match.workers << " participants\n";
}
