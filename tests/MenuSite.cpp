#include "../startup/fonts/MenuSite.h"
#include "../startup/fonts/MenuSources.h"
#include <cstdio>

using namespace startup::suite;
using namespace startup::suite::MenuFaces;
namespace {
    struct Point { short x,y; bool on; };
    struct Glyph {
        unsigned short code{},advance{};
        Buffer contours;
        short bounds[4]{};
    };
    struct Font {
        unsigned short id{};
        std::string tag,full,library;
        Buffer glyphs;
        short metrics[3]{};
        unsigned char language{},bold{},italic{};
    };
    static_assert(sizeof(Point)==6 && sizeof(Glyph)==40 && sizeof(Font)==144);
    template<class T> Buffer one(const T& value) {
        auto* first=reinterpret_cast<const unsigned char*>(&value);
        return {first,first+sizeof(T),first+sizeof(T)};
    }
    bool fields() {
        Point x{43,-300,true},y=x;
        auto a=one(x),b=one(y);
        Glyph p{123,55,one(a)},q{123,55,one(b)};
        Font u{55,"face","other","source",one(p)},v=u;
        v.glyphs=one(q);
        const auto same=[&]{return identical(one(u),one(v));};
        if (!same() || glyphCount(one(u))!=1) return false;
        y.on=false;
        if (same()) return false;
        y.on=true;
        ++q.advance;
        if (same()) return false;
        --q.advance;
        ++q.bounds[2];
        if (same()) return false;
        --q.bounds[2];
        v.full="new";
        if (same()) return false;
        v.full=u.full;
        v.italic=1;
        if (same()) return false;
        v.italic=0;
        if (!same() || !identical({},{})) return false;
        Bytes data{1,2,3},actual=data;
        Mapping style{"regular"};
        auto hit=[&]{return matches(data,{actual.data(),actual.size()},"en","en",style,"regular");};
        if (!hit()) return false;
        ++actual.back();
        if (hit()) return false;
        --actual.back();
        style.bold=true;
        return !hit() && !matches(data,{actual.data(),actual.size()},"en","ja",{"regular"},"regular");
    }
    bool repacked() {
        Source s{"test",3,"","test","2de640f64dd2a242cbac6300fd516848d7a38a0ef3454d4f3060282dfde3d833"};
        auto pack=[&](Bytes data) {
            s.bytes={67,87,83,15,11,0,0,0};
            s.bytes.insert(s.bytes.end(),data.begin(),data.end());
            return s.valid();
        };
        // Independent zlib vectors for "abc" at three levels and a changed payload.
        if (!pack({120,1,75,76,74,6,0,2,77,1,39}) || !s.recompressed ||
            !pack({120,218,75,76,74,6,0,2,77,1,39}) || pack({120,1,75,76,74,1,0,2,78,1,40}) ||
            !pack({120,1,1,3,0,252,255,97,98,99,2,77,1,39})) return false;
        s.bytes.push_back(1);
        if (s.valid()) return false;
        s.bytes.pop_back();
        s.bytes[3]++;
        if (s.valid()) return false;
        s.bytes[3]--;
        s.bytes[7]=4;
        return !s.valid();
    }
    bool archive() {
        Bytes table(105);
        auto word=[&](unsigned i,unsigned x){std::memcpy(table.data()+i,&x,4);};
        word(0,0x00415342);word(4,105);word(8,36);word(12,3);
        word(16,1);word(20,1);word(24,10);word(28,13);word(44,1);
        table[60]=10;
        std::memcpy(table.data()+61,"interface",10);
        word(79,4);word(83,100);
        std::memcpy(table.data()+87,"fonts_cn.swf",13);
        Source files[]{{"fonts_cn.swf",4,"","face"}};
        std::size_t offsets[1]{};
        auto found=[&]{offsets[0]=0;return findMembers(table,table.size(),files,offsets);};
        if (!found() || offsets[0]!=100) return false;
        for (std::size_t n=0;n<100;++n) {
            offsets[0]=0;
            if (findMembers(std::span(table).first(n),table.size(),files,offsets)) return false;
        }
        word(12,7);
        if (found()) return false;
        word(12,3);word(83,102);
        if (found()) return false;
        word(83,100);word(79,0x40000004);
        return !found();
    }
}
int check(HMODULE mod) {
    if (!fields() || !archive() || !repacked()) return 6;
    const Reader r{{PluginImage::mapped(mod)}};
    const auto site=r.find();
    if (!site) return 7;
    std::vector<unsigned char> copy(r.data.size());
    std::memcpy(copy.data()+r.code.begin,r.data.data()+r.code.begin,r.code.end-r.code.begin);
    Reader alt=r;
    alt.data=copy;
    if (alt.find()!=site) return 8;
    for (auto address:{site.parse,site.caller-1,site.caller-17,site.destroy,site.destroy+33}) {
        copy[address-r.base]^=1;
        if (alt.find()) return 9;
        copy[address-r.base]^=1;
    }
    std::printf("PASS Menu framework call, ABI, assets, glyphs and fallback\n");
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
