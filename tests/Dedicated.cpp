// Optional offline validation. Open known local mod images without executing them.
#include "../startup/kid/PluginFilter.h"
#include "../startup/records/ModexSite.h"
#include "../startup/pixels/ImageSite.h"
#include <array>
#include <cstdio>
#include <vector>

using namespace startup::suite;

bool filters() {
    using namespace KidFilter;
    std::array<Byte,0x480> normal{},light{};
    normal[0x478]=2;
    light[0x439]=2;
    light[0x47a]=0x23;
    light[0x47b]=1;
    Byte rules[160]{};
    const Byte *a=normal.data(),*b=light.data();
    std::memcpy(rules+16,&a,8);
    std::memcpy(rules+96,&b,8);
    rules[48]=rules[128]=1;
    for (int mask=0;mask<4;++mask) {
        rules[9]=mask&1;
        rules[89]=(mask>>1)&1;
        for (auto id:{0x2012345u,0xfe123456u,0xfe124456u,0xff000020u,0xffu}) {
            const bool first=(id>>24)==2,second=(id>>12)==0xfe123;
            const bool expected=mask==0?first||second:mask==1?!first&&second:
                                mask==2?first&&!second:!first&&!second;
            if (match(rules,sizeof(rules),id)!=(expected?Decision::accept:Decision::reject)) return false;
        }
    }
    rules[9]=rules[89]=0;
    if (match(rules,80,0x2000001)!=Decision::accept || match(rules,80,0x1000001)!=Decision::reject) return false;
    normal[0x478]=1;
    if (match(rules,80,0x1000001)!=Decision::accept || match(rules,81,0)!=Decision::native) return false;
    for (int at:{9,48,72,89,128,152}) {
        const auto save=rules[at];
        rules[at]=255;
        if (match(rules,160,0)!=Decision::native) return false;
        rules[at]=save;
    }
    rules[152]=1;
    return match(rules,160,0)==Decision::native && match(nullptr,80,0)==Decision::native;
}

bool check(PluginImage image,int which) {
    if (!image.base) return false;
    std::vector<unsigned char> copy(image.data.size());
    for (auto region:{image.code,image.constants})
        std::memcpy(copy.data()+region.begin,image.data.data()+region.begin,region.end-region.begin);
    image.data=copy;
    const auto first=[&]()->std::uintptr_t {
        switch (which) {
        case 1:return ModexCells::Reader{{image}}.find(false).cache;
        case 2:return KidFilter::Reader{{image}}.find().predicate;
        default:return Images::Reader{{image}}.photo().load;
        }
    };
    const auto start=first();
    if (!start) return false;
    std::vector<std::uintptr_t> touches;
    if (which==1) {
        auto x=ModexCells::Reader{{image}}.find(false);
        touches={x.cache,x.seek,x.insert,x.assign,x.runtime,x.release,x.first-1,x.second-1,
                 x.seekReturn-1,x.insertReturn-1,x.cache+0x290};
    } else if (which==2) {
        auto x=KidFilter::Reader{{image}}.find();
        if (!x.criteria) return false;
        copy.at(x.criteria-image.base+0x27)^=1;
        const auto reduced=KidFilter::Reader{{image}}.find();
        if (!reduced || reduced.criteria || reduced.predicate!=x.predicate) return false;
        copy.at(x.criteria-image.base+0x27)^=1;
        touches={x.predicate,x.predicate+0xc8,x.predicate+0x2e8,x.caller-1,x.caller-12};
    } else {
        auto x=Images::Reader{{image}}.photo();
        if (!x.buttons || x.move) return false;
        touches={x.release,x.load,x.caller-1,x.caller-8,x.caller-12,x.caller-0x6e};
    }
    for (auto addr:touches) {
        copy.at(addr-image.base)^=1;
        if (first()) return false;
        copy.at(addr-image.base)^=1;
    }
    // Model a routine update that moves plugin code or changes linked
    // logging while retaining the adapter. The direct edges and their
    // consumers remain independently guarded above.
    const auto changed=which==1?ModexCells::Reader{{image}}.find(false).first-0x30:
        which==2?KidFilter::Reader{{image}}.find().criteria+0x13:
                 Images::Reader{{image}}.photo().caller+0x60;
    copy.at(changed-image.base)^=1;
    if (first()!=start) return false;
    copy.at(changed-image.base)^=1;
    image.base+=0x100000;
    if (first()!=start+0x100000) return false;
    std::vector<RUNTIME_FUNCTION> rows(image.functions.begin(),image.functions.end());
    rows.insert(rows.end(),image.functions.begin(),image.functions.end());
    image.functions=rows;
    return !first();
}
int wmain(int argc,wchar_t** argv) {
    if (!filters()) return 1;
    std::puts("PASS KID file filters, full/light, exclusions, mixed rules and changes");
    if (argc==1) return 0;
    if (argc!=4) return 2;
    for (int i=1;i<argc;++i) {
        auto file=CreateFileW(argv[i],GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                              nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) return 3;
        auto section=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
        CloseHandle(file);
        if (!section) return 4;
        auto base=MapViewOfFile(section,FILE_MAP_READ,0,0,0);
        CloseHandle(section);
        if (!base) return 5;
        const bool ok=check(PluginImage::mapped(static_cast<HMODULE>(base)),i);
        if (!UnmapViewOfFile(base) || !ok) return 5+i;
        std::printf("PASS route %d moved image, changed adapter and ambiguous match\n",i);
    }
    return 0;
}
