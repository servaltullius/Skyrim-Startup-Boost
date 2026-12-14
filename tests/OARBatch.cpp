#include "StartupBatch.h"
#include <cassert>
#include <random>
#include <utility>
#include <vector>

int main()
{
    StartupBatch::Names names;
    std::vector<std::string> list{ "A.hkx", "a.hkx", "A.hkx", "x.hkx" };
    assert(names.find(list, "A.hkx") == 0);
    assert(names.find(list, "a.hkx") == 1);
    assert(!names.find(list, "notPresent.hkx"));
    std::mt19937 rng(130);
    for (int i=0;i<6000;++i) {
        std::string k = "path/longname/anim" + std::to_string(rng()%2000);
        auto old = std::ranges::find(list,k);
        auto id = names.find(list,k);
        assert((old == list.end()) == !id);
        if (id) assert(*id == old-list.begin());
        list.push_back(k);
    }
    list.resize(2);
    assert(!names.find(list, "x.hkx"));
    for (int i=0;i<1500;++i) {
        std::vector<std::pair<int,int>> expected;
        const int limit = int(rng()%140);
        const int repeats = int(rng()%80);
        for (int j=0;j<limit;++j) expected.emplace_back(i%2 ? int(rng()%5)-2 : j, j);
        std::shuffle(expected.begin(),expected.end(),rng);
        auto actual = expected;
        for (int j=0;j<repeats;++j)
            std::ranges::sort(expected,[](const auto& a,const auto& b){ return a.first>b.first; });
        StartupBatch::refresh(actual,repeats,[](const auto& value){ return value.first; });
        assert(expected==actual);
    }
}
