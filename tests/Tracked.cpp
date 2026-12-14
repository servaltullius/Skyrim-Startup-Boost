// Test the read choice and fallback using the actual conversion routines,
// without starting MO2, loading Skyrim, or creating a VFS on disk.
#include <Windows.h>
#include <winternl.h>
#include <array>
#include <atomic>
#include <cassert>
#include <iostream>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_set>
namespace spdlog {
struct Sink {template<class... Ts>void info(Ts&&...){ }};
Sink* get(const char*) {return nullptr;}
}
#pragma warning(push)
#pragma warning(disable:4324) // intentionally separate cache lines in per-thread counters
#include "Session.h"
#pragma warning(pop)

namespace usvfs {
#include "conversion.inc"
struct Directory {
    bool folder=false;
    std::string linkTarget="Z:\\mods\\A\\a.dat";
    const Directory& data()const{return *this;}
    bool isDirectory()const{return folder;}
};
auto file=std::make_shared<Directory>();
struct Lookup {
    std::shared_ptr<Directory> findNodeView(std::string_view path,bool*) const {
        return path=="D:\\data\\a.dat"?file:nullptr;
    }
    const Lookup* operator->()const{return this;}
};
struct HookContext {
    using ConstPtr=std::shared_ptr<HookContext>;
    Lookup redirectionTable()const{return {};}
};
struct HookCallContext {bool ok=true;bool active()const{return ok;}};
struct RerouteW {
    static RerouteW create(const HookContext::ConstPtr&,const HookCallContext&,const wchar_t*){return {};}
    bool wasRerouted()const{return true;}
    bool isDirectoryNode()const{return file->folder;}
    const wchar_t* fileName()const{return L"Z:\\mods\\A\\a.dat";}
};
std::unordered_set<std::wstring> k32DeleteTracker;
}
#define READ_CONTEXT() std::make_shared<usvfs::HookContext>()
struct FastNtRerouteState {
    char utf8Buf[1024];
    wchar_t outWBuf[1024];
    UNICODE_STRING usOut{};
    OBJECT_ATTRIBUTES oaOut{};
    bool hasStat=true;
};
struct Wide:std::wstring {
    using std::wstring::wstring;
    explicit operator LPCWSTR()const{return c_str();}
};
Wide CreateUnicodeString(POBJECT_ATTRIBUTES a){return Wide(a->ObjectName->Buffer,a->ObjectName->Length/2);}
struct Choice {bool redirected=true; Wide path;};
Choice expected{true,LR"(\??\Z:\mods\A\a.dat)"};
Choice applyReroute(const usvfs::HookContext::ConstPtr&,const usvfs::HookCallContext&,const Wide&){return expected;}
#include "../startup/tracked/Tracked.h"

int main() {
    using namespace startup::paths;
    using namespace usvfs;
    FastNtRerouteState out{};
    auto run=[&](unsigned selection,Api api=openExisting,std::wstring key=LR"(\??\D:\data\a.dat)"){
        state.store(4+selection);
        Observe stats(api);
        UNICODE_STRING nt{};
        nt.Length=nt.MaximumLength=static_cast<USHORT>(2*key.size());
        nt.Buffer=key.data();
        OBJECT_ATTRIBUTES a{};
        a.ObjectName=&nt;
        a.Attributes=OBJ_CASE_INSENSITIVE;
        return selectExisting(&a,out,HookCallContext{},api,stats);
    };
    k32DeleteTracker.emplace(L"D:\\data\\unrelated");
    assert(!run(0));
    assert(!run(1) && !fault.load());
    for(auto api:{openExisting,createExisting,basicInfo,fullInfo}) {
        assert(run(2,api));
        assert(out.oaOut.ObjectName==&out.usOut && out.oaOut.Attributes==OBJ_CASE_INSENSITIVE);
        assert(!out.hasStat && out.usOut.Length==2*expected.path.size());
    }
    k32DeleteTracker.emplace(L"D:\\data\\a.dat");
    assert(!run(2) && !fault.load());
    k32DeleteTracker.erase(L"D:\\data\\a.dat");
    for(auto key:{LR"(\??\D:\data\missing)",LR"(\??\D:\data\a.dat\)",LR"(\??\D:\data\.\a.dat)",
                  LR"(\??\D:\data\\a.dat)",LR"(\??\D:\data\a.dat:second)"})assert(!run(2,openExisting,key));
    file->folder=true;
    assert(!run(2,createExisting));
    file->folder=false;
    file->linkTarget="Z:\\모드\\한글\\a.dat";
    expected.path=Wide(LR"(\??\Z:\모드\한글\a.dat)");
    assert(!run(1) && !fault.load());
    assert(run(2));
    file->linkTarget="Z:\\other\\unrelated.dat";
    assert(!run(1) && fault.load());
    assert(!run(2));
    std::cout<<"Read-only tracked path tests passed\n";
}
