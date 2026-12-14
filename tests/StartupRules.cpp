#include "Queries.h"
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <numeric>
#include <random>
#include <set>
#include <stack>
#include <string>

struct Entry { std::string formEditorID; };
struct Node {
    int value{};
    std::set<Node*> dependencies;
    bool reference(Node* dest, std::stack<int>& path) const {
        if (dependencies.contains(dest)) {
            path.push(dest->value); path.push(value);
            return true;
        }
        for (auto* item : dependencies)
            if (item->reference(dest,path)) { path.push(value); return true; }
        return false;
    }
};

int main() {
    using namespace startup::rules;
    std::mt19937 rng(9137);
    std::uint64_t hits=0, checks=0;
    Reach<4> q;
    for (int run=0; run<600; ++run) {
        std::vector<Node> group(17);
        for (int i=0; i<17; ++i) group[i].value=i;
        for (int k=0; k<120; ++k) {
            int src=rng()%17, dest=rng()%17;
            if (src>dest) group[src].dependencies.insert(&group[dest]);
            auto* target=&group[rng()%17];
            auto* root=&group[rng()%17];
            std::stack<int> expected, actual;
            auto a=root->reference(target,expected);
            bool b=q.search(root,target,actual);
            assert(a==b && expected==actual);
            ++checks;
        }
    }
    ByLength<Entry*> table;
    std::vector<Entry*> first,second;
    std::vector<Entry> store(1024);
    std::vector<std::string> candidates{"", "FF", "aa", "May", "may", "Long keyword 1!", "Long keyword 2!", "짧은 예시", "x"};
    for (int j=0; j<4000; ++j) {
        auto& items=(j/2000)?first:second;
        if (j%610==0) items.clear();
        std::size_t idx=items.size();
        store[idx].formEditorID=candidates[rng()%candidates.size()];
        items.push_back(&store[idx]);
        auto key=candidates[rng()%candidates.size()];
        auto expected=std::find_if(items.rbegin(),items.rend(),[&](auto* e){return e->formEditorID==key;});
        auto actual=table.find(items,key);
        assert(actual==(expected!=items.rend()?*expected:nullptr));
        if (actual) ++hits;
    }
    std::printf("OK %llu reachability path comparisons, %llu memo hits, %llu/%llu keyword candidates, %llu hits\n",checks,q.hits,table.tried,table.all,hits);
}
