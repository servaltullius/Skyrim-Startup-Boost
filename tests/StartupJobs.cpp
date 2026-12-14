#include "Workers.h"
#include <cassert>
#include <cstdio>
#include <set>
#include <string>
using namespace startup::jobs;
// Exercise joining with work pending, propagated exceptions, independent
// contexts and the worst waiting case of one worker at each level.
int main(){
    assert(plan(0).leaves==1 && plan(1).parents==1 && plan(256).leaves<=24);
    for(auto p:{Counts{1,1},Counts{3,2},Counts{4,12}}){
        std::atomic_size_t completed{};
        std::mutex gate;
        std::set<std::thread::id> roots,leaves;
        std::vector<std::future<unsigned>> output;
        {
            Session s(p);
            assert(current.session==&s);
            { Session child({1,1}); assert(current.session==&child); }
            assert(current.session==&s);
            auto boom=submit<true>([]()->unsigned{throw std::runtime_error("test");});
            bool failed{};
            try { (void)boom.get(); } catch(const std::runtime_error& e) {failed=std::string(e.what())=="test";}
            assert(failed);
            for(unsigned i=0;i<128;++i) {
                output.push_back(submit<true>([&](unsigned k) {
                    assert(current.role==Role::parent);
                    {std::lock_guard hold(gate);roots.insert(std::this_thread::get_id());}
                    std::vector<std::future<unsigned>> values;
                    for(unsigned j=0;j<67;++j) {
                        values.emplace_back(submit<false>([&](unsigned src,unsigned n){
                            assert(current.role==Role::leaf);
                            {std::lock_guard hold(gate);leaves.insert(std::this_thread::get_id());}
                            ++completed;
                            return src*67+n;
                        },k,j));
                    }
                    for(unsigned j=0;j<67;++j)assert(values[j].get()==k*67+j);
                    return k;
                },i));
            }
            assert(s.parents.sent==129);
        }
        assert(completed==128*67 && !current.session);
        for(unsigned i=0;i<128;++i)assert(output[i].get()==i);
        assert(!roots.empty() && roots.size()<=p.parents && !leaves.empty() && leaves.size()<=p.leaves);
        for(auto id:roots)assert(!leaves.contains(id));
        std::printf("OK %u+%u complete=%zu\n",p.parents,p.leaves,completed.load());
    }
    auto future=submit<false>([](std::unique_ptr<int> p){return std::move(p);},std::make_unique<int>(345));
    assert(*future.get()==345);
}
