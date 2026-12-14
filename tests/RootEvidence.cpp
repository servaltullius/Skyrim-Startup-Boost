// SPDX-License-Identifier: GPL-3.0-or-later
#include "../startup/rootcheck/RootEvidence.h"
#include <cassert>
#include <cstdlib>
#include <filesystem>
#include <thread>
#include <vector>
using namespace startup::roots;
namespace fs=std::filesystem;

constexpr bool grammar() {
    constexpr Text a=LR"(G:\Game)";
    constexpr Text n=LR"(G:\Game\Data\SKSE\item.json)";
    bool rel=false;
    if(rootOf(a,L"Data/SKSE/item.json",n,rel)!=L"SKSE"||!rel)return false;
    if(rootOf(a,n,n,rel)!=L"SKSE"||rel)return false;
    if(!rootOf(a,L"Data/SKSE/item2.json",n,rel).empty())return false;
    if(!rootOf(L"G:\\GameX",n,n,rel).empty())return false;
    for(Text path:{L"G:\\Game\\Data\\SKSE",L"G:\\Game\\Data\\SKSE\\",L"G:\\Game\\Data\\SKSE\\..\\file",
        L"G:\\Game\\Data\\SKSE\\CON.ini",L"G:\\Game\\Data\\SKSE\\.\\file",L"G:\\Game\\Data\\~1\\n",
        L"G:\\Game\\Data\\SKSE\\file:x",L"G:\\Game\\Data\\SKSE\\file.",L"G:\\Game\\Data\\SKSE\\\\a",
        L"G:\\Game\\Data\\SKSE\\file?",L"G:\\Game\\Data\\SKSE\\a \\n",L"G:\\Game\\Data\\f\\LPT2"}) {
        if(!rootOf(a,path,path,rel).empty())return false;
    }
    return true;
}
static_assert(grammar());

int main(){
#ifdef _MSC_VER
    _set_error_mode(_OUT_TO_STDERR);
#endif
    auto dir=fs::current_path();
    assert(dir.filename().native().starts_with(L"Proof-"));
    assert(fs::create_directory(L"Data"));
    assert(fs::create_directory(L"Data\\Present"));
    auto physical=[](const auto& p){
        const auto bits=GetFileAttributesW(p.c_str());
        return bits==INVALID_FILE_ATTRIBUTES&&GetLastError()==ERROR_FILE_NOT_FOUND;
    };
    const auto missing=(dir/L"Data\\한글\\absent.ini").native();
    const auto present=(dir/L"Data\\Present\\item").native();
    Evidence a;
    a.begin(Mode::audit,dir.native());
    assert(a.decide(present,present,true,physical)==Choice::original);
    assert(a.decide(missing,missing,false,physical)==Choice::original);
    for(unsigned j=0;j<128;++j){
        SetLastError(526);
        auto x=a.decide(missing,missing,true,physical);
        assert(x==Choice::compare&&GetLastError()==526);
        a.compare(x,false,ERROR_FILE_NOT_FOUND);
    }
    auto stats=a.stop();
    assert(stats.armed&&!stats.used&&!stats.failed&&stats.probed==2&&stats.absent==1&&stats.checked==128);
    assert(a.decide(missing,missing,true,physical)==Choice::original);
    Evidence mismatch;
    mismatch.begin(Mode::fast,dir.native());
    auto check=mismatch.decide(missing,missing,true,physical);
    assert(check==Choice::compare);
    mismatch.compare(check,false,ERROR_PATH_NOT_FOUND);
    assert(mismatch.decide(missing,missing,true,physical)==Choice::original);
    assert(mismatch.stop().different==1);
    Evidence b;
    b.begin(Mode::fast,dir.native());
    auto lookup=[&](){
        auto x=b.decide(L"Data/한글/absent.ini",missing,true,physical);
        if(x==Choice::compare)b.compare(x,false,ERROR_FILE_NOT_FOUND);
        return x;
    };
    for(unsigned j=0;j<8;++j)assert(lookup()==Choice::compare);
    assert(lookup()==Choice::missing);
    fs::current_path(dir/L"Data");
    assert(lookup()==Choice::original);
    fs::current_path(dir);
    std::vector<std::thread> test;
    for(unsigned n=0;n<8;++n)test.emplace_back([&]{for(unsigned j=0;j<128;++j)
        assert(lookup()!=Choice::original);});
    for(auto& t:test)t.join();
    assert(fs::create_directory(L"Data\\한글"));
    assert(lookup()==Choice::original);
    stats=b.stop();
    assert(stats.armed && stats.changes==1 && stats.absent==1 && stats.used &&
        stats.checked+stats.used==stats.eligible && stats.relative==1033 &&
        !stats.different&&!stats.failed&&!stats.pending);
    // In raw mode the absence of an intermediate component means PATH_NOT_FOUND
    // before MO2's correction, irrespective of virtual parent presence.
    Evidence raw;
    raw.begin(Mode::fast,dir.native(),true);
    const auto nonexistent=(dir/L"Data\\NotInstalled\\child\\x.json").native();
    auto query=[&](bool parent){
        auto decision=raw.decide(L".\\Data/NotInstalled\\child/x.json",nonexistent,parent,physical);
        if(decision==Choice::compare){
            WIN32_FILE_ATTRIBUTE_DATA info{};
            auto ok=GetFileAttributesExW(nonexistent.c_str(),GetFileExInfoStandard,&info);
            auto err=GetLastError();
            assert(!ok&&err==ERROR_PATH_NOT_FOUND);
            raw.compare(decision,ok!=FALSE,err);
        }
        return decision;
    };
    for(unsigned j=0;j<8;++j)assert(query(j&1)==Choice::compare);
    assert(query(false)==Choice::missing);
    assert(fs::create_directory(L"Data\\newFolder"));
    assert(query(true)==Choice::original);
    for(unsigned j=0;j<8;++j)assert(query(false)!=Choice::missing);
    assert(query(true)==Choice::missing);
    assert(fs::create_directory(L"Data\\NotInstalled"));
    assert(query(false)==Choice::original);
    assert(query(true)==Choice::original);
    stats=raw.stop();
    assert(stats.armed&&stats.changes==2&&stats.used==2&&stats.checked==16&&!stats.failed&&!stats.different);
    Evidence invalid;
    invalid.begin(Mode::fast,dir.native(),true);
    const auto separate=(dir/L"Data\\Another\\x.json").native();
    check=invalid.decide(separate,separate,false,physical);
    assert(check==Choice::compare);
    invalid.compare(check,false,ERROR_FILE_NOT_FOUND);
    assert(invalid.decide(separate,separate,false,physical)==Choice::original);
    assert(invalid.stop().different==1);
}
