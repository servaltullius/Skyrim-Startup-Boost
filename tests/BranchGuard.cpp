// SPDX-License-Identifier: GPL-3.0-or-later
#include "../startup/branches/BranchGuard.h"
#include <cassert>
#include <filesystem>
#include <thread>
#include <vector>

namespace fs=std::filesystem;
using namespace startup::branches;
constexpr bool grammar() {
    constexpr Text base=LR"(D:\Game)";
    constexpr Text nested=LR"(D:\Game\data\한글\Face\item.ini)";
    constexpr Text plain=LR"(D:\Game\Meshes\A\file.json)";
    const auto c=locate(base,L"./data/한글/Face/item.ini",nested);
    if(c.region!=Region::data||!c.relative||c.parent!=LR"(data\한글)")return false;
    const auto a=locate(base,plain,plain);
    if(a.region!=Region::game||a.relative||a.parent!=L"Meshes")return false;
    if(locate(base,L"Data/한글/Face/item.ini",nested).region!=Region::none)return false;
    for(Text p:{LR"(D:\Game\Data\file.esp)",LR"(D:\Game2\Data\Art\x)",
       LR"(D:\Game\Data\a\..) ",LR"(D:\Game\Data\Folder\LPT1.txt)",LR"(D:\Game\Data\Foo\x.)",
       LR"(D:\Game\data\File\..\x)",LR"(D:\Game\DIR~1\file)",LR"(D:\Game\.\a\file)",
       LR"(D:\Game\Alt\file:stream)",LR"(D:\Game\Folder\\name)",LR"(D:\Game\file.bmp)",
       LR"(D:\Game\Folder\*.txt)",LR"(D:\Game\Data\Folder\)",LR"(D:\Game\A \x)",
       LR"(\\?\D:\Game\Data\a\file)"})
        if(locate(base,p,p).region!=Region::none)return false;
    return true;
}
constexpr auto real=[](auto f){return f();};
void sample(Session& s,Text file,Text abs,bool audit){
    SetLastError(5821);
    const auto decision=s.decide(file,abs,real);
    assert(GetLastError()==5821);
    if(audit)assert(decision.decision==Decision::compare);
    const auto ok=::GetFileAttributesW(std::wstring(file).c_str())!=INVALID_FILE_ATTRIBUTES;
    const auto e=::GetLastError();
    assert(!ok&&e==ERROR_PATH_NOT_FOUND);
    s.compare(decision,ok,e);
    assert(::GetLastError()==e);
}
int main(){
    static_assert(grammar());
    const auto here=fs::current_path();
    assert(here.filename().native().starts_with(L"Branch-"));
    assert(fs::create_directory(L"Data"));
    assert(fs::create_directory(L"Data\\Present"));
    const auto fn=(here/L"data\\NotHere\\missing.json").native();
    const auto other=(here/L"Missing\\example.ini").native();
    const auto present=(here/L"data\\Present\\missing.ini").native();
    Session a;
    a.begin(Mode::audit,here.native());
    for(unsigned j=0;j<32;++j){
        sample(a,L"./data/NotHere/missing.json",fn,true);
        sample(a,other,other,true);
    }
    assert(a.decide(present,present,real).decision==Decision::original);
    auto totals=a.stop();
    assert(totals.armed&&totals.checked==64&&totals.relative==32&&!totals.used&&
        !totals.pending&&!totals.different&&!totals.failed);
    Session f;
    f.begin(Mode::fast,here.native());
    std::vector<std::thread> v;
    for(unsigned i=0;i<6;++i)v.emplace_back([&,i]{
        for(unsigned j=0;j<600;++j)
            if(i&1)sample(f,fn,fn,false);else sample(f,other,other,false);
    });
    for(auto& w:v)w.join();
    // A newly created parent makes the native result NAME, not PATH.
    assert(fs::create_directory(L"Data\\NotHere"));
    assert(f.decide(fn,fn,real).decision==Decision::original);
    assert(GetFileAttributesW(fn.c_str())==INVALID_FILE_ATTRIBUTES&&GetLastError()==ERROR_FILE_NOT_FOUND);
    assert(fs::create_directory(L"Data\\NotHere\\missing.json"));
    assert(f.decide(fn,fn,real).decision==Decision::original);
    // An existing directory moved into place must retire the old evidence.
    for(unsigned i=0;i<50;++i)sample(f,other,other,false);
    assert(fs::create_directory(L"Data\\Present\\example.ini"));
    fs::rename(L"Data\\Present",L"Missing");
    assert(f.decide(other,other,real).decision==Decision::original);
    assert(GetFileAttributesW(other.c_str())!=INVALID_FILE_ATTRIBUTES);
    const auto newer=(here/L"DaTa\\Another\\thing").native();
    fs::current_path(here/L"Data");
    assert(f.decide(L"DaTa/Another/thing",newer,real).decision==Decision::original);
    fs::current_path(here);
    totals=f.stop();
    assert(totals.checked&&totals.used&&totals.changes>=2&&totals.wrongCwd==1&&!totals.failed&&
           !totals.different&&!totals.pending&&totals.checked+totals.used==totals.data+totals.game);
    Session bad;
    bad.begin(Mode::fast,here.native());
    auto first=bad.decide(newer,newer,real);
    assert(first.decision==Decision::compare);
    bad.compare(first,true,ERROR_SUCCESS);
    assert(bad.decide(newer,newer,real).decision==Decision::original);
    assert(bad.stop().different==1);
    Session never;
    never.begin(Mode::fast,(here/L"plain").native());
    assert(never.stop().failed==1);
    return 0;
}
