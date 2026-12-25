#include "../startup/pixels/ImageSite.h"
#include <array>
#include <vector>
#include "../startup/pixels/OverlaySize.h"
#include <cstdio>
using namespace startup::suite;
using namespace startup::suite::Images;

enum class Plugin { wheeler, photoMode, either };

// Every direct call between two addresses, by the end of its instruction.
std::vector<std::size_t> calls(const PluginImage& image,std::size_t at,std::size_t end) {
    std::vector<std::size_t> result;
    while (at<end) {
        hde64s inst{};
        const auto size=hde64_disasm(image.data.data()+at,&inst);
        if (!size || (inst.flags & F_ERROR)) return {};
        at+=size;
        if (inst.opcode==0xe8) result.push_back(at);
    }
    return result;
}
// A prepared icon replaces the parser and the rasterizer with all that they call.
int replaced(Reader& alt,std::vector<unsigned char>& copy,const Wheel& w) {
    const auto parse=w.parse-alt.base,raster=w.raster-alt.base;
    const auto inner=calls(alt,raster,raster+0x3e0),outer=calls(alt,parse,parse+0x40e);
    // The last one of the rasterizer converts the finished colors.
    if (inner.size()<8 || outer.size()<7) return 20;
    for (const auto& list:{inner,outer}) for (const auto end:list) {
        copy[end-4]^=1;
        const bool taken=bool(alt.wheel());
        copy[end-4]^=1;
        if (taken) return 21;
        // One level deeper: the first byte of the function that is called.
        const auto target=alt.relative(end);
        copy[target]^=1;
        const bool changed=bool(alt.wheel());
        copy[target]^=1;
        if (changed) return 22;
    }
    // The last named color of SVG: its text, then the number beside the pointer.
    constexpr std::string_view color="yellowgreen";
    const auto text=static_cast<std::size_t>(std::ranges::search(copy,color).begin()-copy.begin());
    const auto pointer=text+alt.read<IMAGE_NT_HEADERS64>(alt.read<IMAGE_DOS_HEADER>(0).e_lfanew).OptionalHeader.ImageBase;
    std::size_t entry{};
    for (std::size_t n=0;n+16<=copy.size() && !entry;n+=8) if (alt.read<std::uint64_t>(n)==pointer) entry=n;
    if (!entry) return 24;
    for (const auto at:{text,entry+8}) {
        copy[at]^=1;
        const bool taken=bool(alt.wheel());
        copy[at]^=1;
        if (taken) return 25;
    }
    // WheelerPixels sends two calls out of the DLL. Only the function that a
    // call had before may stand for it.
    const auto end=inner.back(),before=alt.relative(end);
    const std::array<unsigned char,4> original{copy[end-4],copy[end-3],copy[end-2],copy[end-1]};
    const std::int32_t away=0x7ff00000;
    std::memcpy(copy.data()+end-4,&away,4);
    const CallGraph::Redirect known[]{{end,before}},wrong[]{{end,before+1}},other[]{{end+1,before}};
    const bool ok=alt.wheel(known)==w && !alt.wheel() && !alt.wheel(wrong) && !alt.wheel(other);
    std::ranges::copy(original,copy.begin()+end-4);
    return ok && alt.wheel(known)==w && alt.wheel()==w ? 0 : 23;
}

int check(HMODULE mod,Plugin expected) {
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
    if (bool(w)==bool(p)) return 6;
    const bool wheel=bool(w);
    if (expected!=Plugin::either && wheel!=(expected==Plugin::wheeler)) return 7;
    std::vector<unsigned char> copy(r.data.begin(),r.data.end());
    Reader alt=r;
    alt.data=copy;
    if (alt.wheel()!=w || alt.photo()!=p) return 8;
    if (wheel) if (const auto rc=replaced(alt,copy,w)) return rc;
    if (alt.cubic({}) || alt.cubic(Photo{1,UINTPTR_MAX,1,1})) return 15;
    if (!wheel) {
        const auto cubic=r.cubic(p);
        // Newer builds load icons there, which are never converted from 4K.
        if (bool(cubic)==p.buttons || alt.cubic(p)!=cubic) return 16;
        if (cubic) for (auto address:{p.caller,cubic.from-5,cubic.from-1,cubic.resize,cubic.resize+0x72}) {
            copy[address-r.base]^=1;
            if (alt.cubic(p) || alt.photo()!=p) return 17;
            copy[address-r.base]^=1;
        }
    }
    const std::vector<std::uintptr_t> changes=wheel?
        std::vector<std::uintptr_t>{w.parse,w.raster,w.fromParse-1,w.fromParse-5,w.fromRaster-1,w.fromRaster-20}:
        std::vector<std::uintptr_t>{p.caller-1,p.move,p.release,p.load,p.caller-16};
    for (auto address:changes) {
        if (!address) continue;  // No move function in the icon path.
        copy[address-r.base]^=1;
        if (alt.wheel() || alt.photo()) return 9;
        copy[address-r.base]^=1;
    }
    std::printf("PASS %s native image calls and altered ABI\n",wheel?"Wheeler":"Photo Mode");
    return 0;
}

// Wheeler, Photo Mode, then any number of other supported builds of either.
int wmain(int argc,wchar_t** argv) {
    if (argc<3) return 1;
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
        const auto rc=check(static_cast<HMODULE>(base),i==1?Plugin::wheeler:i==2?Plugin::photoMode:Plugin::either);
        if (!UnmapViewOfFile(base)) return 5;
        if (rc) { std::printf("file %d failed with %d\n",i,rc); return rc; }
    }
    return 0;
}
