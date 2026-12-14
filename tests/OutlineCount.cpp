#include "../startup/outlines/Count.h"
#include <cassert>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <io.h>
#include <iostream>
#include <random>
#include <vector>

using namespace startup::outlines;
using U64=std::uint64_t;
namespace {
struct Count {U64 glyphs{},eligible{},records{},edges{},paths{},merged{},bytes{},straight{};};
struct Stream {
    Bytes body;
    UInt at{};
    UInt read(UInt n) noexcept {
        UInt v{};
        while(n--){
            assert(at<body.size()*8);
            v=(v<<1)|((body[at/8]>>(7-at%8))&1);
            ++at;
        }
        return v;
    }
};
// Independent scalar parser, including all coordinate fields. Compare the stored
// path descriptors at the end of each nonempty run, both normally and grouped.
void scalar(Bytes body,const Plan& p,bool grouped) {
    Stream s{body};
    auto fill=s.read(4);
    assert(s.read(4)==0);
    UInt records{},closed{},open{},edges{},straights{},last{},begin{};
    for(;;){
        const UInt before=s.at;
        if(grouped && !open && closed<p.paths && p.segments[closed].begin==before){
            const auto& run=p.segments[closed];
            const auto q=Cursor::at(body,run.last);
            assert(q.valid(body)&&q.position()==run.last);
            s.at=q.position();
        }
        ++records;
        auto pos=s.at;
        if(s.read(1)){
            if(!open)begin=before;
            ++open;
            ++edges;
            last=pos;
            const auto straight=s.read(1);
            const auto bits=s.read(4)+2;
            if(!straight){
                for(int j=0;j<4;++j)s.read(bits);
            }else {
                ++straights;
                if(s.read(1)){
                    s.read(bits);
                    s.read(bits);
                }else {
                    s.read(1);
                    s.read(bits);
                }
            }
        }else {
            if(open){
                assert(closed<p.paths);
                auto& r=p.segments[closed];
                assert(r.begin==begin && r.last==last && r.end==pos && open==(grouped?1:r.edges));
                open=0;
                ++closed;
            }
            const auto bits=s.read(5);
            if(!bits)break;
            assert(!(bits&24));
            if(bits&1){
                auto n=s.read(5);
                s.read(n);
                s.read(n);
            }
            if(bits&2)s.read(fill);
            if(bits&4)s.read(fill);
        }
    }
    assert(closed==p.paths&&s.at==p.endBit);
    assert(records==p.records-(grouped?p.collapsed():0));
    assert(edges==(grouped?p.paths:p.edges));
    if(!grouped)assert(p.straight==straights);
    while(s.at<body.size()*8)assert(s.read(1)==0);
}
void test(Bytes v,Count& c){
    ++c.glyphs;
    Plan p;
    if(!inspect(v,p))return;
    scalar(v,p,false);
    scalar(v,p,true);
    ++c.eligible;
    c.records+=p.records;
    c.edges+=p.edges;
    c.paths+=p.paths;
    c.merged+=p.collapsed();
    c.straight+=p.straight;
    c.bytes+=v.size();
}
struct Writer {
    std::vector<Byte> v{16};
    UInt at{8};
    void put(UInt n,UInt x){
        while(n--){
            if(at%8==0)v.push_back(0);
            v.back()|=Byte(((x>>n)&1)<<(7-at%8));
            ++at;
        }
    }
};
}
int main(int argc,char** argv){
    Count stats;
    if(argc==2 && !std::strcmp(argv[1],"--pipe")){
        if(_setmode(_fileno(stdin),_O_BINARY)==-1)return 2;
        UInt n{};
        while(std::fread(&n,sizeof(n),1,stdin)==1){
            if(n>(2<<20))return 3;
            std::vector<Byte> v(n);
            if(n && std::fread(v.data(),1,n,stdin)!=n)return 4;
            test(v,stats);
        }
        if(!std::feof(stdin))return 5;
    }else {
        std::mt19937 rnd{173};
        for(unsigned i=0;i<2400;++i){
            Writer w;
            UInt paths=1+rnd()%12;
            for(unsigned k=0;k<paths;++k){
                w.put(6,3);
                auto n=1+rnd()%31;
                w.put(5,n);
                w.put(n,rnd());w.put(n,rnd());w.put(1,1);
                auto edges=1+rnd()%32;
                for(unsigned j=0;j<edges;++j){
                    auto type=rnd()%3;
                    auto width=2+rnd()%16;
                    w.put(1,1);
                    w.put(1,type!=0);
                    w.put(4,width-2);
                    if(type)w.put(1,type==2);
                    if(type==1)w.put(1,rnd());
                    for(unsigned f=0;f<(type?type:4);++f)w.put(width,rnd());
                }
            }
            w.put(6,0);
            test(w.v,stats);
            assert(stats.eligible==i+1);
            Plan p;
            assert(inspect(w.v,p)&&p.paths==paths);
            w.v.pop_back();
            assert(!inspect(w.v,p));
        }
        for(unsigned n:{2u,245u,246u,247u,248u,255u,256u,8192u}){
            auto h=Header::forTag(n,75);
            std::vector<Byte> v(h.length);
            v[0]=Byte(h.flags);
            v[1]=Byte(v.size());
            if(h.width>1)v[2]=Byte(v.size()>>8);
            v[h.length-2]=1;v.back()=13;
            assert(h.match(v,n,13));
            ++v[1];assert(!h.match(v,n,13));--v[1];
            assert(!h.match(v,n,2));
            v.pop_back();assert(!h.match(v,n,13));
        }
        Plan p;
        for(auto item:{std::array<Byte,3>{16,64,0},{16,90,0},{16,32,0},{1,6,0},{16,0,0},{16,4,0}})
            assert(!inspect(item,p));
        for(unsigned j=0;j<15000;++j){
            std::vector<Byte> v(1+(rnd()%64));
            for(auto& b:v)b=Byte(rnd());
            v[0]=16;
            test(v,stats);
        }
    }
    std::cout<<"{\"total\":"<<stats.glyphs<<",\"eligible\":"<<stats.eligible<<",\"records\":"<<stats.records
        <<",\"edges\":"<<stats.edges<<",\"paths\":"<<stats.paths<<",\"collapsed\":"<<stats.merged
        <<",\"bytes\":"<<stats.bytes<<",\"straight\":"<<stats.straight<<"}\n";
}
