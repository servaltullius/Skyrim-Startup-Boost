#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "../startup/receipt/Proof.h"
#include <iostream>
#include <chrono>
#include <unordered_map>
#include <stdexcept>
#include <string_view>
#include <format>

#define ASK(x) do { if(!(x)) throw std::runtime_error(std::to_string(__LINE__)+": " #x); } while(0)
namespace SKSE::log {
std::string result;
template<class... T> void info(std::string_view s,T&&...args){
    result+="[test] "+std::vformat(s,std::make_format_args(args...))+"\n";
}
}
namespace startup::records {
using U32=std::uint32_t;
struct Cell {U32 rawID;bool found;std::string edid;};
struct CellIndex {std::vector<Cell> list;};
struct Sample {std::string name;unsigned filesize,base;const std::string& GetFilename()const{return name;}U32 GetRuntimeFormID(U32 x){return x^base;}};
struct Entry {
    struct {struct {unsigned nFileSizeLow;}info;} identity;
    receipt::Digest contents;
    CellIndex cells;
};
struct Collection{std::unordered_map<std::string,Entry> files;unsigned hashUs{};};
std::string key(std::string_view name){return std::string(name);}
struct Profile {
    std::vector<Sample*> p;
    unsigned GetLoadedModCount(){return 1;}
    unsigned GetLoadedLightModCount(){return static_cast<unsigned>(p.size()-1);}
    Sample** GetLoadedMods(){return p.data();}
    Sample** GetLoadedLightMods(){return p.data()+1;}
};
#define RECEIPT_BUILD "test"
#include "../startup/receipt/Assurance.inl"
}
using namespace startup;
using namespace startup::receipt;

int main(){
    ASK(hex(hash("abc"))=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
    ASK(!valid(hash(nullptr,10)));
    Fields a,b;
    a.text("a");a.text("bc");b.text("ab");b.text("c");
    ASK(a.finish()!=b.finish());
    b.digest({});ASK(!valid(b.finish()));
    a.append("x",Fields::limit);ASK(!valid(a.finish()));
    auto stamp=hash("snapshot");
    Book r;
    r.inputs=stamp;r.sequence=2;r.map=0x800000001ULL;
    for(unsigned i=0;i<r.samples.size();++i)r.samples[i]=hash(std::to_string(i));
    auto s=r.encode();
    Book restored=parse(s);
    ASK(restored.usable(stamp)&&!restored.usable(hash("new"))&&restored.encode()==s);
    ASK(restored.known(1,hash("0"))&&!restored.known(2,hash("0"))&&!restored.known(1,hash("1")));
    ASK(!restored.known(0,hash("0"))&&!restored.known(8193,hash("0")));
    for(std::size_t i=0;i<s.size();++i){
        ASK(!parse(std::string_view(s).substr(0,i)).usable(stamp));
        auto corrupt=s;corrupt[i]^=1;ASK(!parse(corrupt).usable(stamp));
    }
    r.age=renewal;ASK(!parse(r.encode()).usable(stamp));
    ++r.age;ASK(r.encode().empty());
    ASK(!valid(decode(std::string(64,'z'))));
    std::string log="[x] CellReceipt1 "+s+"\r\n[x] OK: Modex API Ready.\r\n[x] No errors or warnings detected.\r\n";
    ASK(logbook(log).encode()==s&&!logbook(log+log).usable(stamp));
    ASK(!logbook(log.substr(0,log.size()-2)).usable(stamp));
    ASK(!logbook(log.substr(0,log.find("[x] OK:"))).usable(stamp));
    std::vector<File> sizes(66,{1,0});
    sizes[0].bytes=costly;
    sizes[64]={costly+1,100};
    sizes[65]={1,11};
    ASK(!alternative(sizes,1)&&alternative(sizes,65)==66);
    sizes[10]={100,9};sizes[22]={101,13};sizes[63]={costly,10000};sizes[17]={0,19};
    ASK(alternative(sizes,1)==23&&!alternative(sizes,0)&&!alternative(sizes,2));
    ASK(!alternative(sizes,8193));
    records::Profile profile;records::Collection data;
    records::Sample first{"a.esm",costly,7},second{"b.esp",1024,8};
    profile.p={&first,&second};
    auto& major=data.files["a.esm"];major.contents=hash("major");
    major.identity.info.nFileSizeLow=costly;major.cells.list={{8,true,"X"},{1,false,{}}};
    auto& minor=data.files["b.esp"];minor.contents=hash("minor");
    minor.identity.info.nFileSizeLow=1024;minor.cells.list={{2,true,"Y"}};
    // No markers are consulted outside this standalone working directory.
    auto run=[&](bool accelerate,bool full,bool fail){
        records::Assurance task;
        bool fast=!full; task.open(profile,&data,fast,1170);
        if(accelerate)task.mode=2;
        auto useA=task.use(first,major.cells,1,true,fast,0);
        if(!useA)task.inspected(1,1000);
        auto useB=task.use(second,minor.cells,2,true,fast,0);
        if(!useB)task.inspected(2,1);
        SKSE::log::result.clear();
        task.seal(2,fail?1:0,2,9,9,task.live,221,222);
        auto out=logbook(SKSE::log::result+"[x] OK: Modex API Ready.\n[x] No errors or warnings detected.\n");
        return std::tuple{out,useA,useB};
    };
    auto [known,c1,c2]=run(false,true,false);
    ASK(!c1&&!c2&&valid(known.inputs)&&valid(known.samples[0]));
    previous()=known;
    auto [on,q1,q2]=run(true,false,false);
    ASK(q1&&!q2&&on.inputs==known.inputs&&on.age==1);
    auto [off,x1,x2]=run(false,false,false);
    ASK(!x1&&x2&&off.inputs==on.inputs);
    auto [bad,w1,w2]=run(true,false,true);ASK(!valid(bad.inputs));
    ++first.base;
    auto [changed,y1,y2]=run(true,false,false);
    ASK(!y1&&!y2&&!valid(changed.inputs));
    --first.base;
    major.cells.list[1].edid="changed";
    auto [changedText,e1,e2]=run(true,false,false);
    ASK(!e1&&!e2&&!valid(changedText.inputs));
    major.cells.list[1].edid="";
    minor.contents=hash("different");
    auto [changedOther,z1,z2]=run(true,false,false);
    ASK(!z1&&!valid(changedOther.inputs));
    minor.contents=hash("minor");
    std::swap(profile.p[0],profile.p[1]);
    records::Assurance order;
    bool fast=true;order.open(profile,&data,fast,1170);
    ASK(!order.matched);
    std::swap(profile.p[0],profile.p[1]);
    records::Assurance version;
    version.open(profile,&data,fast,1597);
    ASK(!version.matched);
    std::cout<<"corruption and truncation "<<s.size()*2<<" cases, age, identity, order, selected file, text, remapping, renewal, cadence ok\n";
}
