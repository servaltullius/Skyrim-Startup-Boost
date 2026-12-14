#define NOMINMAX
#include <Windows.h>
#include "../startup/buffers/EntryText.h"
#include <vector>
#include <thread>
#include <random>
#include <iostream>
#include <algorithm>
using namespace startup::entries;
static void check(bool b){if(!b)throw std::runtime_error("path mismatch");}
static auto original=[](const char* s){
    if(!*s)return std::wstring{};
    int n=static_cast<int>(std::strlen(s));
    int length=MultiByteToWideChar(CP_UTF8,0,s,n,nullptr,0);
    check(length>0);
    std::wstring result(length,L'\0');
    check(MultiByteToWideChar(CP_UTF8,0,s,n,result.data(),length)==length);
    return result;
};
static void exercise(unsigned seed){
    std::mt19937 rng(seed);
    std::vector<std::string> items={"","한글/테스트/가로등.nif","a/s","space in name",std::string("a\0b",3),
                                   "🪴","C:\\mods\\example\\asset.txt","\xf0\x87\x9a","\xc0\xff","abc\x80"};
    for(int n=0;n<4096;++n){
        std::string val(n%521,'x');
        for(char& b:val)b=static_cast<char>(n%2 ? 32+rng()%95 : rng()&255);
        items.emplace_back(std::move(val));
    }
    for(int n=0;n<=64;++n)for(int k=0;k<=n;++k)for(char c:{'\0','\x80','\xff'}){
        auto x=std::string(n,'0');
        if(k<n)x[k]=c;
        items.push_back(x);
    }
    items.emplace_back(32763,'A');
    std::string pack;
    std::vector<Text> ranges;
    for(auto& s:items)ranges.push_back(Text::add(pack,s.data(),s.size()));
    auto source=std::move(pack);
    auto invalid=ranges.back();
    ++invalid.length;
    try{(void)invalid.get(source);check(false);}catch(const std::out_of_range&){}
    for(auto m:{Mode::old,Mode::compare,Mode::move}){
        Count stats;
        for(std::size_t i=0;i<items.size();++i){
            auto input=ranges[i].get(source);
            check(input==items[i] && input.data()[input.size()]==0);
            auto result=take(input,m==Mode::move?std::string{}:items[i],m,stats,original);
            auto ref=original(items[i].c_str());
            check(result==ref);
            auto value=handoff(result,m,stats);
            check(value==ref);
        }
        check(stats.checked==(m==Mode::compare?items.size()*2:0));
        check(stats.moved==(m==Mode::move?items.size():0));
        check(stats.texts==stats.ascii+stats.converted+stats.fallback);
    }
}
int main(){
    check(mode(1,0)==Mode::compare&&mode(0,1)==Mode::move&&mode(1,1)==Mode::old&&mode(-1,1)==Mode::old);
    std::vector<std::thread> threads;
    for(unsigned i=1;i<=8;++i)threads.emplace_back(exercise,i);
    for(auto& t:threads)t.join();
    check(!state.different && state.converted && state.ascii && state.fallback);
    std::cout<<"texts "<<state.texts<<" checked "<<state.checked<<" moved "<<state.moved<<" different "<<state.different<<'\n';
    state.selected=Mode::compare;
    Count stats;
    check(take("wrong","before",Mode::compare,stats,original)==L"before" && state.different==1 && state.selected==Mode::old);
}
