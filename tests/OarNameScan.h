#pragma once
#include "../startup/oar/NameScan.h"
#include <array>
#include <cstdio>
#include <string_view>
#include <thread>
#include <vector>
#include <Windows.h>

inline bool testOarNameScan() {
    using namespace startup::suite::OarNameScan;
    alignas(8) char a[]="abc", b[]="abc", c[]="Abc", d[]="ab", e[]="", f[]="abcd";
    const auto ptr=[](const char* s) { return reinterpret_cast<std::uintptr_t>(s); };
    std::uintptr_t rows[]{ptr(a)|1,ptr(c),ptr(b),ptr(d)|1,ptr(e),ptr(f)};
    auto check=[&](std::string_view path,int index) {
        const Query q{rows,6,path.data(),path.size()};
        const auto result=unequalPrefix(q);
        return result.eligible && result.skip==index && referenceEnd(q)==index;
    };
    if (!check("abc",0) || !check("Abc",1) || !check("abcd",5) ||
        !check("ab",3) || !check("none",5) || !check(std::string_view("abc!",3),0)) return false;
    // Replace a name in place, then restore it without changing any address.
    a[0]='X';
    if (!check("abc",2)) return false;
    a[0]='a';
    if (!check("abc",0)) return false;
    if (unequalPrefix({rows,6,"a\0c",3}).eligible || unequalPrefix({rows,6,nullptr,1}).eligible ||
        unequalPrefix({rows,6,"",0}).eligible || unequalPrefix({rows,6,a,2049}).eligible ||
        unequalPrefix({rows,1,a,3}).eligible || unequalPrefix({nullptr,2,a,3}).eligible ||
        unequalPrefix({rows,-1,a,3}).eligible || unequalPrefix({rows,65535,a,3}).eligible) return false;
    std::uintptr_t shortList[]{ptr(a),1,ptr(c)};
    if (unequalPrefix({shortList,3,c,3}).eligible || unequalPrefix({shortList,3,a,3}).skip) return false;
    std::vector<std::uintptr_t> many(65534,ptr(a));
    if (unequalPrefix({many.data(),65534,b,3}).skip || unequalPrefix({many.data(),65534,d,2}).skip!=65533)
        return false;
    SYSTEM_INFO si{};
    GetSystemInfo(&si);
    const auto page=si.dwPageSize;
    auto area=static_cast<char*>(VirtualAlloc(nullptr,2*page,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE));
    if (!area) return false;
    DWORD old{};
    bool ok=VirtualProtect(area+page,page,PAGE_NOACCESS,&old)!=FALSE;
    if (ok) {
        // A three-byte string_view at a page boundary need not be terminated.
        std::memcpy(area+page-3,"abc",3);
        ok=check({area+page-3,3},0);
        std::memcpy(area+page-4,"Abc",4);
        shortList[0]=ptr(area+page-4)|1;
        shortList[1]=ptr(a);
        ok=ok && unequalPrefix({shortList,3,b,3}).skip==1;
        // A hit must not touch the next entry.
        shortList[1]=ptr(area+page);
        const auto r=unequalPrefix({shortList,3,c,3});
        ok=ok && r.eligible && r.skip==0;
    }
    if (!VirtualFree(area,0,MEM_RELEASE) || !ok) return false;
    std::array<std::thread,3> workers;
    std::array<int,3> result{};
    for (std::size_t i=0;i<workers.size();++i) {
        workers[i]=std::thread([&,i] {
            for (int j=0;j<250;++j) if (!check("Abc",1) || !check("abc",0) || !check("absent",5)) return;
            result[i]=1;
        });
    }
    for (auto& w:workers) w.join();
    if (result!=std::array<int,3>{1,1,1}) return false;
    std::puts("PASS OAR name scan: live prefix, exact bytes, in-place changes, bounds, pages and threads");
    return true;
}
