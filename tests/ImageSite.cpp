#include "../startup/pixels/ImageSite.h"
#include <vector>
#include "../startup/pixels/OverlaySize.h"
#include <cstdio>
using namespace startup::suite;
using namespace startup::suite::Images;

int check(HMODULE mod,bool wheel) {
    unsigned char header[29]{137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,0,0,7,128,0,0,4,56,8,6};
    Extent size;
    ValidatedSizes seen;
    if (!size.read(header) || size.w!=1920 || size.h!=1080 || seen.contains(1920,1080,28)) return 11;
    seen.remember(size.w,size.h,28);
    if (!seen.contains(1920,1080,28) || seen.contains(1920,1080,87) || seen.contains(3840,2160,28)) return 12;
    if (!fits(3840,2160) || fits(3840,2161) || fits(0,1) || fits(SIZE_MAX,SIZE_MAX)) return 13;
    header[24]=16;
    if (size.read(header)) return 14;
    const Reader r{{PluginImage::mapped(mod)}};
    const auto w=r.wheel();
    const auto p=r.photo();
    if (static_cast<bool>(w)!=wheel || static_cast<bool>(p)==wheel) return wheel?6:7;
    std::vector<unsigned char> copy(r.data.size());
    for (auto b:{r.code,r.constants})
        std::memcpy(copy.data()+b.begin,r.data.data()+b.begin,b.end-b.begin);
    Reader alt=r;
    alt.data=copy;
    if (alt.wheel()!=w || alt.photo()!=p) return 8;
    if (alt.cubic({}) || alt.cubic(Photo{1,UINTPTR_MAX,1,1})) return 15;
    if (!wheel) {
        const auto cubic=r.cubic(p);
        if (!cubic || alt.cubic(p)!=cubic) return 16;
        for (auto address:{p.caller,p.caller+0xd3,p.caller+0xd7,cubic,cubic+0x73}) {
            copy[address-r.base]^=1;
            if (alt.cubic(p) || alt.photo()!=p) return 17;
            copy[address-r.base]^=1;
        }
    }
    const std::vector<std::uintptr_t> changes=wheel?
        std::vector<std::uintptr_t>{w.parse,w.raster,w.fromParse-1,w.fromRaster-1,w.fromRaster-20}:
        std::vector<std::uintptr_t>{p.caller-1,p.move,p.release,p.load,p.caller-16};
    for (auto address:changes) {
        copy[address-r.base]^=1;
        if (alt.wheel() || alt.photo()) return 9;
        copy[address-r.base]^=1;
    }
    std::printf("PASS %s native image calls and altered ABI\n",wheel?"Wheeler":"Photo Mode");
    return 0;
}

int wmain(int argc,wchar_t** argv) {
    if (argc!=3) return 1;
    for (int i=1;i<=2;++i) {
        const auto file=CreateFileW(argv[i],GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                                    nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) return 2;
        const auto map=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
        CloseHandle(file);
        if (!map) return 3;
        const auto base=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
        CloseHandle(map);
        if (!base) return 4;
        const auto rc=check(static_cast<HMODULE>(base),i==1);
        if (!UnmapViewOfFile(base)) return 5;
        if (rc) return rc;
    }
    return 0;
}
