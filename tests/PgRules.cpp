#include "../startup/patterns/PgRules.h"
#include "../startup/suite/ScopedImport.h"
#include <shlwapi.h>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>
#pragma comment(lib,"shlwapi.lib")

using namespace startup::suite;
using namespace startup::suite::PgRules;

// Exercise the actual Windows import of this test process, without
// executing any code from the inspected game plugin.
static BOOL WINAPI control(LPCWSTR,LPCWSTR) { return 77; }
__declspec(noinline) static BOOL shellCall() { return PathMatchSpecW(L"abc",L"*xyz"); }

static int threads() {
    const auto me=GetCurrentThreadId();
    const auto elsewhere=[](auto job) {std::thread(job).join();};
    Turn single;
    if (single.apply(me,L"file",L"*xyz*",PathMatchSpecW) || single.finish().visits) return 20;
    single.start(me,false);
    elsewhere([&] {single.apply(GetCurrentThreadId(),L"file",L"*xyz*",PathMatchSpecW);});
    single.apply(me,L"file",L"*xyz*",PathMatchSpecW);
    if (single.finish().visits!=1) return 21;
    single.apply(me,L"file",L"*xyz*",PathMatchSpecW);
    if (single.finish().visits!=1) return 22;

    // While one thread is inside, another gets the answer of Windows at once.
    Turn taken;
    taken.start(0,true);
    int inner{};
    taken.apply(me,L"file.nif",L"*xyz*",[&](auto path,auto rule) {
        elsewhere([&] {inner=taken.apply(GetCurrentThreadId(),L"a.nif",L"*.nif",PathMatchSpecW);});
        return PathMatchSpecW(path,rule);
    });
    const auto held=taken.finish();
    if (!inner || held.visits!=1 || held.passed!=1) return 23;

    // A worker comes first, as in PGLite. The data thread still uses the rules.
    Turn shared;
    shared.start(0,false);
    elsewhere([&] {shared.apply(GetCurrentThreadId(),L"file",L"*xyz*",PathMatchSpecW);});
    std::atomic<int> wrong{};
    std::vector<std::thread> workers;
    for (unsigned n=0;n<4;++n) workers.emplace_back([&,n] {
        for (unsigned i=0;i<20000;++i) {
            const auto path=L"meshes\\test_"+std::to_wstring(i*4+n)+(i%5?L"\\item.nif":L"\\lod\\item.nif");
            for (const auto rule:{L"*\\LOD\\*",L"*_lod.*",L"*.nif"})
                if (shared.apply(GetCurrentThreadId(),path.c_str(),rule,PathMatchSpecW)!=PathMatchSpecW(path.c_str(),rule)) ++wrong;
        }
    });
    for (auto& worker:workers) worker.join();
    const auto sum=shared.finish();
    if (wrong || sum.different || !sum.used || sum.used+sum.checked!=sum.eligible || sum.visits<=1 || sum.visits+sum.passed!=240001) return 24;
    std::puts("PASS PGLite turns: one owner, a taken turn, a worker first, four threads and closed sessions");
    return 0;
}

int check(HMODULE mod) {
    ScopedImport local{"PathMatchSpecW",reinterpret_cast<void*>(&control)};
    if (shellCall() || !local.resolve(GetModuleHandleW(nullptr),"shlwapi.dll") || !local.change(true)) return 18;
    const auto result=shellCall();
    if (!local.change(false) || result!=77 || shellCall() || *local.slot!=local.original) return 19;
    std::puts("PASS live local Windows import and restoration");
    ScopedImport call{"PathMatchSpecW",nullptr};
    if (!call.locate(mod,"SHLWAPI.dll") || call.locate(mod,"KERNEL32.dll")) return 6;
    ScopedImport absent{"NoSuchMethod",nullptr};
    if (absent.locate(mod,"SHLWAPI.dll")) return 7;
    int a{},b{},c{};
    void* value=&a;
    ScopedImport owner{"mock",&b,&value,&a};
    if (!owner.change(true) || value!=&b) return 8;
    value=&c;
    if (owner.change(false) || value!=&c) return 9;
    value=&b;
    if (!owner.change(false) || value!=&a || owner.attached) return 10;
    std::puts("PASS PGLite scoped import, absent API and ownership conflict");

    Trial audit,fast;
    audit.audit=true;
    auto same=[&](const wchar_t* path,const wchar_t* rule) {
        return audit.apply(path,rule,PathMatchSpecW)==fast.apply(path,rule,PathMatchSpecW);
    };
    for (unsigned i=0;i<10000;++i) {
        auto path=L"meshes\\test_"+std::to_wstring(i)+L"\\item.nif";
        for (const auto rule:{L"*\\LOD\\*",L"*_lod.*",L"*\\DynamicLoweredHoods",L"*\\cameras\\*",L"*.nif"})
            if (!same(path.c_str(),rule)) return 11;
    }
    const auto used=fast.used;
    for (const auto str:{L"meshes\\\uac00\\item.nif",L"mesh\\LOD\\file.nif",L"mesh\\lod\\a.nif",
                         L"a;b",L"",L"foo/thing.nif"})
        if (!same(str,L"*\\lod\\*") || fast.used!=used) return 12;
    for (auto rule:{L"*lo?*",L"*foo;bar*",L"*abc**",L"*ab*",L"*foo bar*",L"*.nif",L"*.*",L""})
        if (!same(L"meshes\\item.nif",rule) || fast.used!=used) return 13;
    if (used<38000 || !audit.matched || fast.sequence!=audit.sequence || audit.different || fast.different ||
        fast.checked!=1024+(fast.eligible-1024)/128 || audit.checked!=audit.eligible || audit.used) return 14;
    if (!bounded(std::wstring(260,L'x').c_str(),259).empty() || !bounded(nullptr,65).empty() ||
        !miss(std::wstring(259,L'a'),L"*xyz*") || miss(L"file",L"*abc??")) return 15;
    Trial broken;
    unsigned calls{};
    auto always=[&](auto,auto){++calls;return TRUE;};
    for (int i=0;i<3000;++i) if (!broken.apply(L"file",L"*xyz*",always)) return 16;
    if (broken.different!=1 || broken.used || calls!=3000) return 17;
    std::puts("PASS PGLite Windows parity, Unicode, limits and permanent fallback");
    return threads();
}
int wmain(int argc,wchar_t** argv) {
    if (argc!=2) return 1;
    for (int i=1;i<=1;++i) {
        const auto file=CreateFileW(argv[i],GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                                    nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) return 2;
        const auto map=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
        CloseHandle(file);
        if (!map) return 3;
        const auto base=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
        CloseHandle(map);
        if (!base) return 4;
        const auto rc=check(static_cast<HMODULE>(base));
        if (!UnmapViewOfFile(base)) return 5;
        if (rc) return rc;
    }
    return 0;
}
