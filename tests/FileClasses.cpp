#include "../startup/fileclasses/FileClasses.h"
#include <cassert>
#include <thread>
#include <vector>
#include <string>
#include <iostream>
using namespace startup::fileclasses;

struct CheckLog {
    unsigned lines{}, final{};
    template<class... Args> void info(const char*,Args... a){
        const U fields[]={static_cast<U>(a)...};
        if constexpr(sizeof...(a)==15) {
            assert(fields[14]==lines++);
            assert(fields[7]>0&&fields[8]>=fields[9]);
        }else{
            static_assert(sizeof...(a)==14);
            assert(fields[9]==lines&&fields[11]==40000);
            assert(!fields[12]&&!fields[13]);
            ++final;
        }
    }
};

void use(){
    Scope measured(true,Operation::Open,[]{return name(L"skin.DDS");});
    measured.nt(0);
}

int main(){
    using namespace std::literals;
    static_assert(topic("actor.ESl"sv)==Topic::Plugin);
    static_assert(topic(L"file.STRINGS"sv)==Topic::Strings);
    static_assert(topic("a.123456789012"sv)==Topic::Other);
    static_assert(topic("*.esp"sv)==Topic::Plugin);
    static_assert(topic("file."sv)==Topic::Other);
    static_assert(topic(L"C:/"sv)==Topic::Folder);
    static_assert(topic("message.json"sv)==Topic::Settings);
    static_assert(topic(L"letter.GFX"sv)==Topic::Interface);
    static_assert(topic("a/?"sv)==Topic::Pattern);
    static_assert(topic("a.b/xyz"sv)==Topic::Other);
    static_assert(topic("file.abcdefghijk"sv)==Topic::Other);
    assert(!name(static_cast<const char*>(nullptr)).token);
    assert(!name(reinterpret_cast<const char*>(3)).token);
    struct Text {const wchar_t* Buffer; unsigned Length, MaximumLength;};
    Text s{L"asset.nif.bin",18,32};
    struct Attr {Text* ObjectName;} attrs{&s};
    assert(ntName(&attrs).group==Topic::Mesh);
    s.MaximumLength=14;
    assert(!ntName(&attrs).token);
    s.Length=3;
    assert(!ntName(&attrs).token);
    SetLastError(456);
    use();
    assert(!depth&&!nativeDepth&&GetLastError()==456);
    survey.begin();
    use();
    use();
    survey.signal(1);
    survey.signal(2);
    {
        Scope w(false,Operation::Attributes,[]{SetLastError(2);return name(L"Missing.ini");});
        assert(GetLastError()==456);
        {Scope inner(false,Operation::Profile,[]{assert(false);return Name{};});use();}
        SetLastError(ERROR_PATH_NOT_FOUND);
        w.win(false);
    }
    assert(GetLastError()==ERROR_PATH_NOT_FOUND&&!depth&&!nativeDepth);
    survey.signal(3);
    {
        Scope outer(true,Operation::Create,[]{return name("mod.dat");});
        use();
        outer.nt(static_cast<LONG>(0xc0000034UL));
    }
    std::vector<std::thread> threads;
    for(int i=0;i<4;++i)threads.emplace_back([](){for(int j=0;j<10000;++j)use();});
    for(auto& t:threads)t.join();
    CheckLog test;
    SetLastError(231);
    finish(test,GetCurrentProcessId());
    assert(test.lines==4&&test.final==1&&GetLastError()==231);
    auto tid=GetCurrentThreadId();
    auto check=[&](U id,U n){
        for(auto& r:survey.rows)if(r.label==id){
            assert(r.calls==n&&r.names==n&&r.fresh==1&&r.initial<=r.elapsed);
            return;
        }
        assert(false);
    };
    check(key(tid,0,false,Operation::Open,Topic::Image,Status::Success),2);
    check(key(tid,2,false,Operation::Attributes,Topic::Ini,Status::PathMissing),1);
    check(key(tid,2,true,Operation::Open,Topic::Image,Status::Success),1);
    check(key(tid,3,false,Operation::Create,Topic::Data,Status::NameMissing),1);
    survey.signal(1);
    assert(survey.lost==1);
}
