#include "../startup/resolve/CheckedNames.h"
#include <cassert>
#include <iostream>
#include <stdexcept>

using namespace startup::names;
struct Fake {
    using Record=int*;
    struct Binding { unsigned epoch; ID id; };
    int first{},second{};
    Record actual=&first, liveRecord=&first;
    unsigned epoch=1,calls=0,lookups=0;
    bool failing=false;
    Record original(const std::string&) { ++calls; return actual; }
    Record lookup(const Binding& b) { ++lookups; return b.id ? liveRecord : nullptr; }
    bool live(const Binding& b) const { return b.epoch==epoch; }
    std::optional<Binding> learn(Request r,Record) {
        if (failing) throw std::bad_alloc{};
        if (r.plugin!="Foo.esl" || r.local!=0x123) return {};
        return Binding{epoch,Slot{2,true}.encode(r.local)};
    }
};

int main() {
    using namespace std::literals;
    const std::string key="Foo.esl|0x123";
    auto r=parse(key);
    assert(r && r->plugin=="Foo.esl" && r->local==0x123);
    assert(parse("one.esp|00123")->local==0x123);
    assert(parse("one.esp|0XABCd")->local==0xabcd);
    assert(parse("abc DEF.esp|FFE01234")->local==0xffe01234);
    for (auto bad : {"|0ABC"sv,"EditorID"sv,"foo|0x"sv,"abc|+1"sv," foo|1"sv,
         "abc|123456789"sv,"foo|123|2"sv,"foo| -4"sv,"bar|NaN"sv,"foo|1\0"sv}) assert(!parse(bad));
    assert(!parse(std::string(260,'a')+"|1"));
    assert((Slot{0,true}.encode(0xab1234)==0xfe000234u));
    assert((Slot{4095,true}.encode(0xFFFFFFFF)==0xfeffffffu));
    assert((Slot{4096,true}.encode(1)==0));
    assert((Slot{0,false}.encode(0xAB123456)==0x123456));
    assert((Slot{253,false}.encode(0xDDAABBCC)==0xFDAABBCC));
    assert((Slot{254,false}.encode(1)==0));
    {
        Index<Fake> idx(false);
        Fake f;
        for (int i=0;i<1025;i++) assert(idx.resolve(f,key)==&f.first);
        assert(idx.counts.learned==1 && idx.counts.checked==12 && idx.counts.fast==1012 && f.calls==13);
        // Replacing the record at the same ID is immediately observed.
        f.liveRecord=f.actual=&f.second;
        assert(idx.resolve(f,key)==&f.second);
        f.actual=f.liveRecord=nullptr;
        assert(idx.resolve(f,key)==nullptr);
        f.actual=&f.first;
        ++f.epoch;
        assert(idx.resolve(f,key)==&f.first && idx.disabled() && idx.counts.stale==1);
    }
    {
        Index<Fake> idx(true);
        Fake f;
        for (int i=0;i<1100;i++) assert(idx.resolve(f,key)==&f.first);
        assert(f.calls==1100 && !idx.counts.fast && idx.counts.checked==1099);
        f.actual=&f.second;
        assert(idx.resolve(f,key)==f.actual && idx.disabled() && idx.counts.mismatch==1);
        idx.release();
        assert(idx.resolve(f,key)==f.actual);
    }
    {
        Index<Fake> idx(false);
        Fake f;
        f.actual=nullptr;
        assert(idx.resolve(f,key)==nullptr && !idx.counts.learned);
        f.actual=&f.first;
        for (auto other : {"foo.esl|123","EditorID","Foo.esl|124","Foo.esl|123suffix"})
            assert(idx.resolve(f,other)==&f.first && !idx.counts.learned);
        f.failing=true;
        assert(idx.resolve(f,key)==f.actual && f.calls==6 && idx.disabled() && idx.counts.failed==1);
    }
    {
        Index<Fake> idx(false,0);
        Fake f;
        for (int i=0;i<10;i++) assert(idx.resolve(f,key)==&f.first);
        assert(f.calls==10 && !idx.counts.reuse && !idx.counts.learned);
    }
    std::cout<<"CheckedNames parse, full/light IDs, inventory changes, live replacement, fallback and audit OK\n";
}
