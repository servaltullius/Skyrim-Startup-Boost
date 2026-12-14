#include "../startup/resourcework/Ordered.h"
#include "../startup/resourcework/InlineGroups.h"
#ifdef STARTUP_BOOST
# include <boost_unordered.hpp>
template<class K, class V> using Map = boost::unordered_flat_map<K, V>;
template<class T> using Set = boost::unordered_flat_set<T>;
#else
# include <unordered_map>
# include <unordered_set>
template<class K, class V> using Map = std::unordered_map<K, V>;
template<class T> using Set = std::unordered_set<T>;
#endif
#include <atomic>
#include <cassert>
#include <chrono>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>

using namespace std::chrono_literals;

static void sequence(std::size_t n, std::size_t limit, std::size_t span, bool interrupt)
{
    const auto main = std::this_thread::get_id();
    std::atomic_size_t committed{}, initialized{}, busy{}, issued{}, done{};
    std::vector<int> called(n,0);
    bool broken=false;
    try {
        const auto used = startup::ordered<std::unique_ptr<unsigned>>(
            n,limit,span,
            [&](std::size_t i)->std::optional<std::unique_ptr<unsigned>> {
                assert(std::this_thread::get_id()!=main);
                assert(i < committed.load()+span);
                ++called[i];
                ++issued;
                ++busy;
                if (i%29==0) std::this_thread::sleep_for(150us);
                --busy;
                ++done;
                if (i%11==3) throw std::runtime_error("test exception");
                if (i%5==1) return {};
                ++initialized;
                return std::make_unique<unsigned>(static_cast<unsigned>(i*3));
            },
            [&](std::size_t i, std::optional<std::unique_ptr<unsigned>> record){
                assert(std::this_thread::get_id()==main);
                assert(i==committed.load());
                if (interrupt && i==9) throw std::logic_error("early exit");
                const bool prepared = span && limit && n>1;
                assert(record.has_value()==(prepared && i%11!=3 && i%5!=1));
                if (record) assert(**record==i*3);
                ++committed;
            });
        assert(used<=(std::min)(limit,span));
        assert(committed==n);
        for(auto k : called) assert(k==(span && limit && n>1 ? 1 : 0));
    } catch(const std::logic_error&) { broken=true; }
    assert(interrupt==broken);
    assert(!busy && issued==done);
}

static void groups() {
    using Values=Set<std::string>;
    using Short=startup::InlineSet<std::string,Values>;
    using Langs=Map<int,Short>;
    using Small=startup::InlineMap<int,Short,Langs>;
    Map<int,Map<int,Values>> originals;
    Map<int,Small> candidate;
    std::mt19937 rng(31892);
    for(int j=0; j<76000; ++j) {
        int id=rng()%6000;
        int key=id%2 ? 1 : rng()%12;
        std::string text=id%3 ? std::to_string(id) : std::to_string(rng()%7);
        if (id%17==0) text.append(67,'_');
        if (id%73==0) text.append("\0Z",2);
        originals[id][key].emplace(text);
        candidate[id][key].emplace(std::move(text));
    }
    assert(candidate.size()==originals.size());
    for(const auto& [id,langs]: originals){
        std::size_t count=0;
        auto range=langs.begin();
        candidate.at(id).visit([&](int lang,const Short& strings){
            assert(range!=langs.end() && range->first==lang);
            ++range;
            const auto& expected=langs.at(lang);
            assert(expected.size()==strings.size());
            assert(!strings.empty() && strings.first()==*expected.begin());
            auto it=expected.begin();
            strings.visit([&](const auto& s){ assert(it!=expected.end() && *it==s);++it; });
            assert(it==expected.end());
            ++count;
        });
        assert(count==langs.size() && range==langs.end());
    }
    Short empty;
    assert(empty.empty());
    empty.visit([](const auto&){assert(false);});
}

int main() {
    for(int pass=0;pass!=4;++pass) {
        for(std::size_t n:{0,1,2,17,511})
            for(auto jobs:{0,1,4,8})
                for(auto size:{0,1,3,10})
                    sequence(n,jobs,size,false);
        sequence(1000,6,8,true);
    }
    groups();
    std::cout<<"ordered, failure, cancellation and duplicate ordering passed\n";
}
