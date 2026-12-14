#include "../startup/inflate/Hints.h"
#include "../startup/inflate/RecordUse.h"
#include <array>
#include <cstdlib>
#include <iostream>
#include <vector>

namespace {
using namespace startup::inflate;
using List=std::vector<unsigned char>;
void check(bool b){if(!b)std::abort();}
List frame(unsigned seed) {
    // zlib frame with one uncompressed 512-byte DEFLATE block.
    List x={0x78,1,1,0,2,0xff,0xfd};
    for(unsigned i=0;i<512;++i)x.push_back(static_cast<unsigned char>(i+seed));
    uLong sum=adler32(1,x.data()+7,512);
    for(int i=24;i>=0;i-=8)x.push_back(static_cast<unsigned char>(sum>>i));
    return x;
}
}
int main(){
    using namespace startup::inflate;
    auto a=frame(1),other=frame(2),bad=a,trailing=a;
    bad[34]^=1;
    trailing.push_back(0);
    Index x(4<<20,0); // force every candidate to share the same bucket
    x.add(a,512); x.add(a,512); x.add(other,512);
    x.add(bad,512); x.add(a,511); x.add(a,513); x.add(trailing,512);
    x.add(a,0);x.add({},512);x.add(a,maximum+1);
    auto r=x.summary();
    check(r.candidates==10&&r.expanded==2&&r.duplicates==1&&r.invalid==4&&r.ignored==3);
    check(r.output==1024 && r.input==2*a.size());
    check(x.match(a,512)&&x.match(other,512));
    check(!x.match(bad,512)&&!x.match(trailing,512)&&!x.match(a,511)&&!x.match(a,513));
    check(!x.match({},512)&&!x.match(a,0));
    for(unsigned i=3;i<25;++i)x.add(frame(i),512);
    check(x.summary().limited==12&&x.summary().expanded==12);
    const auto copy=a;
    a[13]^=1;
    check(!x.match(a,512)&&x.match(copy,512)&&!std::memcmp(x.match(copy,512),copy.data()+7,512));
    Index empty(1);
    empty.add(copy,512);
    check(!empty.match(copy,512)&&empty.summary().limited==1);
    List f(42+24+24+4);
    auto set=[&](std::size_t at,U32 value){ std::memcpy(f.data()+at,&value,4); };
    set(0,startup::records::tag("TES4"));set(4,18);
    set(24,startup::records::tag("HEDR"));set(28,12);
    set(42,startup::records::tag("GRUP"));set(46,static_cast<U32>(52+copy.size()));
    set(66,startup::records::tag("CELL"));set(70,static_cast<U32>(4+copy.size()));set(74,0x40000);
    set(90,512);
    f.insert(f.end(),copy.begin(),copy.end());
    Index pack(4<<20);
    check(!pack.append(f,[]{return true;}));
    f.push_back(0);
    check(!pack.append(f,[]{return false;})&&!pack.match(copy,512));
    f.pop_back();
    check(pack.append(f,[]{return false;})&&pack.match(copy,512));
    auto hints=std::make_unique<Hints>();
    check(!(*hints)(copy,512)&&!hints->load(copy));
    Index unrequested(4<<20);
    check(unrequested.append(f,[]{return false;},*hints)&&!unrequested.match(copy,512));
    hints->observe(copy,512);
    auto hex=hints->hex();
    check(hex.size()==Hints::byteSize*2&&(*hints)(copy,512));
    // These two requests have the same inexpensive fingerprint. It is only a hint.
    check((*hints)(bad,512)&&!(*hints)({},512));
    List raw;
    for(std::size_t i=0;i<hex.size();i+=2)
        raw.push_back(static_cast<unsigned char>(std::stoul(hex.substr(i,2),nullptr,16)));
    auto loaded=std::make_unique<Hints>();
    check(loaded->load(raw)&&(*loaded)(copy,512)&&!(*loaded)(other,512));
    Index ready(4<<20);
    check(ready.append(f,[]{return false;},*loaded)&&ready.match(copy,512)&&!ready.match(bad,512));
    List rawOut(512);
    auto streamTest=[&](bool cached){
        auto input=copy;
        z_stream st{};
        check(inflateInit(&st)==Z_OK);
        st.next_in=input.data();st.avail_in=static_cast<uInt>(input.size());
        st.next_out=rawOut.data();st.avail_out=512;
        const Request req(st);
        check(req.valid() && req.idle(st) && !req.consumed(st));
        if(cached) {
            std::memset(rawOut.data(),0,512);
            z_stream saved;
            std::memcpy(&saved,&st,sizeof saved);
            req.deliver(ready.match(input,512));
            check(!std::memcmp(&st,&saved,sizeof st));
        } else {
            check(::inflate(&st,0)==Z_STREAM_END && req.consumed(st) && !req.idle(st));
            input.back()^=1;
            check(!req.consumed(st));
        }
        check(inflateEnd(&st)==Z_OK && !std::memcmp(rawOut.data(),copy.data()+7,512));
    };
    streamTest(false);streamTest(true);
    z_stream invalid{};
    invalid.next_in=bad.data();invalid.next_out=bad.data()+8;
    invalid.avail_in=512;invalid.avail_out=512;
    check(!Request(invalid).valid());
    std::cout<<"compressed records: OK\n";
}
