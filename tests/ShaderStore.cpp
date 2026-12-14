// Compile in an x64 developer shell with /std:c++latest /DNOMINMAX bcrypt.lib
#include "../startup/shaders/BlobStore.h"
#include <cassert>
#include <iostream>
using namespace StartupShaders;

int wmain(int argc,wchar_t** argv) {
    auto empty=hash(Bytes{'a','b','c'});
    assert(empty[0]==0xba && empty[1]==0x78 && empty[31]==0xad);
    if (argc>1) {
        auto fingerprint=hash(read(argv[1]));
        assert(fingerprint[0]==0xdd && fingerprint[1]==0x62 && fingerprint[31]==0xc2);
    }
    Stream a,b,c,d;
    a.string("AA"); a.string("B");
    b.string("A"); b.string("AB");
    c.string(nullptr); d.string("");
    assert(a.finish()!=b.finish() && c.finish()!=d.finish());
    Bytes code(64,0);
    std::memcpy(code.data(),"DXBC",4);
    Cache validEntries{{a.finish(),Record{code,Bytes{'w',0}}},{b.finish(),Record{code,{}}}};
    const auto saved=encode(validEntries);
    assert(decode(saved)==validEntries);
    auto bad=[](auto& bytes) {
        try { (void)decode(bytes); return false; } catch (...) { return true; }
    };
    for (size_t i=0;i<saved.size();++i) {
        auto copy=saved;
        copy[i]^=1;
        assert(bad(copy));
        copy.resize(i);
        assert(bad(copy));
    }
    for (size_t index:{0,4,40}) {
        auto copy=saved;
        std::fill_n(copy.data()+index,4,Byte{255});
        auto sum=hash(View(copy).first(copy.size()-32));
        std::ranges::copy(sum,copy.end()-32);
        assert(bad(copy));
    }
    if (argc>2) {
        auto cache=decode(read(argv[2]));
        assert(!cache.empty() && decode(encode(cache))==cache);
        std::cout<<cache.size()<<" real entries verified\n";
    }
    std::cout<<"Shader cache tests passed\n";
}
