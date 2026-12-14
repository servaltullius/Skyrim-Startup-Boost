#include "../startup/buffers/Groups.h"
#include "../startup/buffers/GroupsAudit.h"
#include <iostream>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <random>
#include <array>
#include <filesystem>
#include <memory>
using namespace startup::groups;
static void check(bool b){if(!b)throw std::runtime_error("mismatch");}
using Textures=std::unordered_map<unsigned,std::array<std::wstring,3>>;
struct Key {
    std::wstring modKey;
    unsigned formID{};
    std::string subMODL;
    bool operator==(const Key&)const=default;
};
struct Attributes {
    bool isWeighted{},isSinglepassMATO{},isFacegen{},isBodySlideShapeData{},isIgnored{},isDummyUse{};
    unsigned recType{};
    Textures alternateTextures;
    bool operator==(const Attributes&)const=default;
};
struct Slot{std::string subModel;bool operator==(const Slot&)const=default;};
struct Use {
    Key formKey;
    Attributes attributes;
    Slot element;
    bool operator==(const Use&)const=default;
};
struct Ref {unsigned pathIndex{};Use* use{};};
struct Context {bool isSinglepassMATO{},isGrass{};Textures alternateTextures;};
struct Member {
    Key formKey;
    Attributes attributes;
    std::vector<Ref> uses;
    Context context;
    unsigned variantNumber{};
    std::vector<std::filesystem::path> paths;
};
struct Family {
    std::vector<std::filesystem::path> basePaths;
    bool isBaseUnpatched{};
    std::vector<Ref> unpatchedUses;
    std::vector<Member> members;
};
void fingerprint(){
    std::vector<std::filesystem::path> paths{L"a",L"가"};
    std::unordered_map<std::filesystem::path,std::vector<Use>> sources;
    Use u;
    u.formKey.modKey=L"한글";
    u.element.subModel="first";
    u.attributes.alternateTextures[2][0]=L"foo";
    u.attributes.alternateTextures[1][2]=L"sub";
    for(auto& p:paths)sources[p].push_back(u);
    auto family=std::make_shared<Family>();
    family->basePaths=paths;
    family->members.emplace_back();
    family->members[0].uses.push_back({0,&sources.at(paths[0]).front()});
    family->members[0].uses.push_back({1,&sources.at(paths[1]).front()});
    const std::vector groups{family};
    auto sig=[&]{
        Output v;v.inspect(paths,sources,groups);
        check(v.records==2&&v.members==1&&v.links==2);
        return std::pair(v.value,v.second);
    };
    auto v=sig();
    auto& textures=sources.at(paths[1]).front().attributes.alternateTextures;
    textures.rehash(300);
    check(v==sig());
    textures[1][2]=L"SUB";
    check(v!=sig());
    textures[1][2]=L"sub";
    check(v==sig());
    std::reverse(family->members[0].uses.begin(),family->members[0].uses.end());
    check(v!=sig());
}
int main(){
    check(choose(-1,1).fast==false && !choose(1,-1).fast && choose(1,1).check);
    std::mt19937 rng(108);
    Stats st;
    std::array<int,70> ids{};
    for(unsigned k=0;k<2048;++k){
        Seen<const int*> fast(true),base(false);
        std::unordered_set<const int*> ref;
        for(unsigned i=0;i<512;++i){
            auto r=rng()%(k%70+1);
            auto* p=r?&ids.at(r-1):nullptr;
            auto value=ref.insert(p).second;
            check(fast.add(p,st)==value&&base.add(p,st)==value);
        }
    }
    check(st.spills>0&&st.shortChecks>0);
    Stats a,b;
    for(unsigned n:{0u,1u,2u,3u,6u,7u,8u,16u,817u,100000u}){
        std::vector<Use> ref,fast,slow;
        for(unsigned i=0;i<n;++i){
            Use u;
            u.formKey.modKey=std::to_wstring(i)+L"-테스트 종속성";
            u.formKey.formID=i;
            u.attributes.isWeighted=i%2;
            if(i%9==0)u.attributes.alternateTextures[2][1]=L"textures/테스트";
            u.element.subModel=std::to_string(i);
            ref.push_back(u);
            append(slow,std::move(u),false,a);
            check(ref.back()==u);
            if(i%2==0)append(fast,u,true,b);
            else append(fast,std::move(u),true,b);
        }
        check(ref==fast && ref==slow);
        auto cmp=[](const auto&x,const auto&y){return x.formKey.formID%11<y.formKey.formID%11;};
        std::ranges::sort(ref,cmp);std::ranges::sort(fast,cmp);
        check(ref==fast);
    }
    check(b.oldElements<a.oldElements&&b.growth<a.growth&&b.moves&&b.inserts==a.inserts);
    check(b.extraSlots*sizeof(Use)<=(48u<<20));
    fingerprint();
    std::cout<<"membership "<<2048*512<<" items "<<a.inserts<<" old "<<a.oldElements<<" new "<<b.oldElements<<" spills "<<st.spills<<"\n";
}
