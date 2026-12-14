#include "../startup/scratchio/Storage.h"
#include <cassert>
#include <thread>
#include <vector>

using namespace startup::pathscratch;

int main(){
    Pool pool;
    std::wstring a,b;
    std::string c;
    assert(!pool.take(4,a,b,c));
    pool.begin(Mode::compare);
    auto* slot=pool.take(4,a,b,c);
    assert(slot && slot->empty() && !pool.take(4,a,b,c));
    a=L"old";
    b.assign(512,L'p');
    c.assign(512,'k');
    slot->joined.assign(392,L't');
    auto* owner=std::exchange(slot,nullptr);
    pool.put(slot,a,b,c);
    assert(!slot && owner && c.size()==512);
    pool.put(owner,a,b,c);
    assert(!owner && a.empty() && b.empty() && c.empty());
    auto* second=pool.take(4,a,b,c);
    assert(second && second->joined.empty() && a.empty() && b.empty() && c.empty());
    assert(second->warm.load()==1 && b.capacity()>=512 && c.capacity()>=512);
    c.assign(maxUnits+1,'x');
    pool.put(second,a,b,c);
    second=pool.take(4,a,b,c);
    assert(second && c.capacity()<=maxUnits);
    pool.fail(*second);
    assert(pool.mode()==Mode::off);
    assert(pool.stop().busy==1);
    pool.put(second,a,b,c);
    assert(pool.stop().busy==0);

    pool.begin(Mode::reuse);
    std::vector<std::thread> threads;
    for(unsigned t=0;t<12;++t)threads.emplace_back([&,t]{
        std::wstring file,base;
        std::string code;
        for(unsigned i=0;i<7000;++i){
            auto* w=pool.take(t%4,file,base,code);
            if(!w)continue;
            assert(w->joined.empty()&&base.empty()&&code.empty()&&file.empty());
            base.assign(16+t,static_cast<wchar_t>(L'X'+t));
            code.assign(66+t,static_cast<char>('a'+t));
            w->stored.fetch_add(1);
            assert(base.back()==static_cast<wchar_t>(L'X'+t) && code.back()==static_cast<char>('a'+t));
            pool.put(w,file,base,code);
            assert(!w && file.empty() && base.empty() && code.empty());
        }
    });
    for(auto& t:threads)t.join();
    auto r=pool.stop();
    assert(!r.busy && r.different==1 && r.claims==r.stored+3 && r.stored>1000);
}
