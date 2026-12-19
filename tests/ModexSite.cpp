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
    std::vector<unsigned char> copy(r.data.size());
    for (auto region:{r.code,r.constants})
        std::memcpy(copy.data()+region.begin,r.data.data()+region.begin,region.end-region.begin);
    alt.data=copy;
    if (!alt.find(false)) return 7;
    for (const auto p:{site.first-1,site.second-1,site.cache+0x43c,site.cache+0x4d0,
                       site.cache+0x34a-1,site.cache+0x2be-1,site.cache+0x47c-1,
                       site.cache+0x2a2,site.seek,site.insert,site.assign,site.release,site.runtime}) {
        copy[p-r.base]^=1;
        if (alt.find(false)) return 8;
        copy[p-r.base]^=1;
    }
    copy[site.first-r.base-0x1b0+0x650]^=1;
    if (!alt.find(false)) return 11;
    copy[site.first-r.base-0x1b0+0x650]^=1;
    alt.base+=0x100000;
    if (alt.find(false).cache!=site.cache+0x100000) return 9;
    std::vector<RUNTIME_FUNCTION> rows(r.functions.begin(),r.functions.end());
    for (auto row:r.functions)
        if (row.BeginAddress==site.first-0x1b0-r.base) rows.push_back(row);
    alt.functions=rows;
    if (alt.find(false)) return 10;
    std::puts("PASS Modex original, relocated image, changed calls/ABI, ambiguous owner");
    return 0;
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
