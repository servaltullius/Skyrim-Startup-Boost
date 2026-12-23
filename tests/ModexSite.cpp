#include "../startup/records/ModexSite.h"
#include <cstdio>
#include <vector>

using namespace startup::suite;
using namespace startup::suite::ModexCells;

int check(HMODULE mod) {
    const Reader r{{PluginImage::mapped(mod)}};
    const auto site=r.find(false);
    if (!site) return 6;
    auto alt=r;
    std::vector<unsigned char> copy(r.data.begin(),r.data.end());
    alt.data=copy;
    if (!alt.find(false)) return 7;
    const auto refused=[&](std::uintptr_t p) {
        copy[p-r.base]^=1;
        const bool none=!alt.find(false);
        copy[p-r.base]^=1;
        return none;
    };
    for (const auto p:{site.first-1,site.second-1,site.insertReturn-5,site.insertReturn-4,site.insertReturn-1,
                       site.seekReturn-1,site.cache,site.seek,site.insert,site.assign,site.release,site.runtime})
        if (!refused(p)) return 8;
    // Every helper the adapter uses is tied to a call in the cache function.
    const auto size=[&]{
        for (const auto& row:r.functions) if (row.BeginAddress==site.cache-r.base) return row.EndAddress-row.BeginAddress;
        return DWORD{};
    }();
    for (const auto target:{site.assign,site.release,site.runtime}) {
        unsigned tied{};
        for (auto p=site.cache;p+5<=site.cache+size;++p)
            if (r.data[p-r.base]==0xe8 && r.relative(static_cast<PluginImage::Index>(p-r.base+5))+r.base==target) tied+=refused(p+1);
        if (!tied) return 12;
    }
    // A prepared record replaces the loop that reads one cell. Each of its
    // calls has to lead to the known function.
    unsigned calls{};
    bool loop{};
    for (auto at=site.cache-r.base;at<site.seekReturn-r.base;) {
        hde64s inst{};
        const auto length=hde64_disasm(copy.data()+at,&inst);
        if (!length || (inst.flags & F_ERROR)) return 14;
        at+=length;
        if (inst.opcode!=0xe8) continue;
        loop|=r.relative(at)+r.base==site.runtime;
        if (!loop) continue;
        ++calls;
        if (!refused(r.base+at-4)) { std::printf("accepted call at cache+0x%zx\n",at-(site.cache-r.base)); return 15; }
    }
    if (calls<12) return 16;
    // The ID of the game function that reads the sub-record type.
    const auto id=[&](std::uint32_t value) {
        for (auto at=site.seekReturn-r.base-0x400;at<site.seekReturn-r.base;++at) {
            const auto target=r.data[at]==0xe8 ? r.relative(at+5) : 0;
            for (auto n=target;target && r.code.contains(n,0xb0) && n<target+0xb0;++n)
                if (r.read<std::uint32_t>(n)==value) return n;
        }
        return PluginImage::Index{};
    };
    for (const auto value:{13988u,13990u,13991u}) if (const auto at=id(value); !at || !refused(r.base+at)) return 17;
    if (site.seekReturn==site.cache+0x4d1) {  // 2.2.1
        for (const auto offset:{0x34a-1,0x2be-1,0x47c-1,0x2a2}) if (!refused(site.cache+offset)) return 13;
        // Later code of the caller may change.
        if (refused(site.first-0x1b0+0x650)) return 11;
    }
    alt.base+=0x100000;
    if (alt.find(false).cache!=site.cache+0x100000) return 9;
    std::vector<RUNTIME_FUNCTION> rows(r.functions.begin(),r.functions.end());
    for (auto row:r.functions)
        if (site.first-r.base>row.BeginAddress && site.first-r.base<row.EndAddress) rows.push_back(row);
    alt.functions=rows;
    if (alt.find(false)) return 10;
    std::printf("PASS Modex original, relocated image, %u calls of the loop, changed calls/ABI, ambiguous owner\n",calls);
    return 0;
}

// Any number of supported builds.
int wmain(int argc,wchar_t** argv) {
    if (argc<2) return 1;
    for (int i=1;i<argc;++i) {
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
        if (rc) { std::printf("file %d failed with %d\n",i,rc); return rc; }
    }
    return 0;
}
