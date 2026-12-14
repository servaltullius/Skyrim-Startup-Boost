#include "../startup/ordered/Order.h"
#include <stdexcept>
#include <iostream>
#include <unordered_map>
#include <random>
#include <chrono>
using namespace startup::ordered;
using Path=std::filesystem::path;
using Text=std::vector<std::pair<std::string,int*>>;
using Table=std::unordered_map<Path,unsigned>;
void require(bool b){if(!b)throw std::runtime_error("mismatch");}
static int values[5000];
static u64 hits{},queries{},tested{},pathCases{},fallbacks{};
static std::mt19937 rng{47565};
std::string word(std::size_t n){
    std::string s(n,'a');
    for(auto& c:s)c=static_cast<char>(rng()%11u==0?rng()%256:'a'+rng()%6);
    return s;
}
template<unsigned Bits>
void exercise(const Text& data) {
    FirstSubstring<int*,Bits> idx;
    require(!idx.ready() && !idx.first("abc",tested).has_value());
    require(!idx.build(data,1));
    require(!idx.ready() && idx.build(data));
    require(!idx.build(data) && idx.ready());
    auto test=[&](std::string_view s){
        auto x=idx.first(s,tested);
        if(s.size()<3){require(!x);return;}
        auto it=std::find_if(data.begin(),data.end(),[&](auto& item){return item.first.find(s)!=std::string::npos;});
        require(x.has_value() && *x==(it==data.end()?nullptr:it->second));
        ++queries;
        hits+=it!=data.end();
    };
    for(std::string_view w:{"aaa","aaaa","AAAA","AaA","keyword","a","aa","","한글","한글 a","abc","null","shared-1"})test(w);
    test(std::string("a\0a",3));
    for(unsigned i=0;i<2000;++i){
        auto& s=data[rng()%data.size()].first;
        if(i%2 || s.size()<3)test(word(3+rng()%16));
        else test(std::string_view(s).substr(rng()%(s.size()-2),3+rng()%24));
    }
}
void search() {
    Text x={{"aaa",values+1},{"aaaa",values+2},{"AaA",values+3},{"keyword",values+4},
            {std::string("a\0a",3),values+5},{"한글 abc",values+6},{"abc",values+7},
            {"null",nullptr},{"null",values+8},{"shared-1-z",values+9},{"shared-1",values+10}};
    for(int i=0;i<1100;i++)x.emplace_back(word(rng()%37),values+i);
    exercise<1>(x);
    exercise<15>(x);
    std::reverse(x.begin(),x.end());
    exercise<2>(x);exercise<14>(x);
    Text empty;
    FirstSubstring<int*> e;
    require(!e.build(empty));
    empty.emplace_back("a",values);
    require(!e.build(empty));
    empty.emplace_back("bbb",values);
    require(e.build(empty,1));
    require(e.first("bbb",tested).value()==values);
}
void paths(const Table& map,bool required){
    PathOrder<Table> index;
    require(!index.build(map,0));
    require(!index.ready());
    if(!index.build(map)){
        ++fallbacks;
        require(!required && !index.ready());
        return;
    }
    require(index.size()==map.size() && !index.build(map));
    std::vector<Path> normal;
    for(auto& row:map)normal.push_back(row.first);
    std::ranges::sort(normal);
    std::vector<bool> seen(map.size());
    for(std::size_t i=0;i<map.size();++i){
        ++pathCases;
        require(normal[i].native()==index.path(i).native());
        require(&map.at(normal[i])==&index.value(i));
        require(index.taken(i)==seen[i]);
        require(index.available(normal[i],i)==map.size());
        for(int count=0;count<3;++count){
            auto target=rng()%map.size();
            auto available=index.available(normal[target],i);
            require(available==((target>i && !seen[target])?target:map.size()));
            if(available<map.size()){
                index.claim(target);
                seen[target]=true;
                require(index.available(normal[target],i)==map.size());
            }
        }
        require(index.available(L"not there",i)==map.size());
    }
}
int main(){
    require(choose(1,0).fast && choose(1,1).audit && !choose(1,-1).fast && !choose(-1,1).audit);
    search();
    Table repeated={{L"meshes//a//z.nif",1},{L"meshes\\a\\a.nif",2},
                    {L"meshes\\a\\b.nif",3},{L"meshes/aa/한글.nif",4}};
    PathOrder<Table> collapsed;
    require(collapsed.build(repeated) && collapsed.separators()==2 && !collapsed.resorted());
    paths(repeated,true);
    Table mixed={{L"\\\\server\\share\\a",1},{L"meshes\\b.nif",2},{L"Z:/test.nif",3}};
    PathOrder<Table> exact;
    require(exact.build(mixed) && exact.resorted());
    paths(mixed,true);
    paths({},false);paths({{Path(),0},{L"plain",2}},false);
    paths({{L"aaaaaaaa",1},{L"aaaa/1",2},{L"aaa/한글",3},{L"a/z",4},{L"a",5},
           {L"aa",6},{L"a1",7},{L"a/b",8},{L"aaa",9},{L"Z/B",10}},true);
    paths({{L"\\\\server\\share\\a",1},{L"c:\\a\\b",2},{L"C:b",3},{L"/",4},{L"//device",5},
           {L"//a",6},{L"\\a",7},{L"//a//b",8},{L"a/b",9},{L"./a",10}},false);
    Table t;
    for(unsigned i=0;i<58000;++i){
        auto p=Path(L"meshes")/(L"한글_"+std::to_wstring(rng()%37))/(std::to_wstring(rng()%8000)+L"_x.NIF");
        t.emplace(std::move(p),i);
    }
    paths(t,true);
    std::cout<<"queries="<<queries<<" hits="<<hits<<" candidates="<<tested
             <<" paths="<<pathCases<<" fallback_groups="<<fallbacks<<'\n';
}
