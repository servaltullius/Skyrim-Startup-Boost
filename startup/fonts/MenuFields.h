#pragma once
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>
#include <span>

namespace startup::suite::MenuFaces {
    // Release MSVC x64. Only the original plugin constructs and destroys
    // its nested objects. Never free a plugin allocation in this DLL.
    struct Buffer {
        const unsigned char *first{},*last{},*limit{};
        std::size_t count(std::size_t stride) const noexcept {
            const auto begin=reinterpret_cast<std::uintptr_t>(first);
            const auto end=reinterpret_cast<std::uintptr_t>(last);
            const auto cap=reinterpret_cast<std::uintptr_t>(limit);
            if ((!begin && cap) || end<begin || cap<end || (end-begin)%stride || (cap-begin)%stride)
                return SIZE_MAX;
            return (end-begin)/stride;
        }
    };
    struct Mapping { std::string name; bool bold{},italic{}; };
    struct alignas(16) Input { const unsigned char* first; std::size_t size; };
    static_assert(sizeof(Mapping)==40 && sizeof(std::string)==32 && sizeof(Buffer)==24);
    static_assert(offsetof(Mapping,bold)==32 && offsetof(Mapping,italic)==33 && sizeof(Input)==16);

    inline Buffer nested(const unsigned char* p) {
        Buffer v;
        std::memcpy(&v,p,sizeof(v));
        return v;
    }
    // No session reuses a prepared face before one live comparison with the
    // original parser. The font setup decides which request comes first. Also
    // compare the first prepared request and each newly recompressed library.
    inline bool needsComparison(bool audit,unsigned checked,unsigned index,bool newLayout) noexcept {
        return audit || !checked || !index || newLayout;
    }
    inline std::size_t glyphCount(const Buffer& faces) noexcept {
        const auto n=faces.count(144);
        if (n>8) return SIZE_MAX;
        std::size_t total{};
        for (std::size_t i=0;i<n;i++) {
            const auto count=nested(faces.first+i*144+104).count(40);
            if (count>65535) return SIZE_MAX;
            total+=count;
        }
        return total;
    }
    inline bool identical(const Buffer& a,const Buffer& b) noexcept {
        const auto n=a.count(144);
        if (n>8 || n!=b.count(144)) return false;
        for (std::size_t i=0;i<n;++i) {
            const auto x=a.first+i*144,y=b.first+i*144;
            // ID, names, metrics, supplemental language and style. Ignore padding.
            if (std::memcmp(x,y,2) || std::memcmp(x+128,y+128,9)) return false;
            for (auto k:{8,40,72})
                if (*reinterpret_cast<const std::string*>(x+k)!=*reinterpret_cast<const std::string*>(y+k)) return false;
            const auto g=nested(x+104),h=nested(y+104);
            const auto m=g.count(40);
            if (m>65535 || m!=h.count(40)) return false;
            for (std::size_t j=0;j<m;++j) {
                const auto s=g.first+j*40,t=h.first+j*40;
                if (std::memcmp(s,t,4) || std::memcmp(s+32,t+32,8)) return false;
                const auto u=nested(s+8),v=nested(t+8);
                const auto contours=u.count(24);
                if (contours>65535 || contours!=v.count(24)) return false;
                for (std::size_t r=0;r<contours;++r) {
                    const auto c=nested(u.first+r*24),d=nested(v.first+r*24);
                    const auto points=c.count(6);
                    if (points>65535 || points!=d.count(6)) return false;
                    for (std::size_t p=0;p<points;++p)
                        if (std::memcmp(c.first+p*6,d.first+p*6,5)) return false;
                }
            }
        }
        return true;
    }

    using Bytes=std::vector<unsigned char>;
    inline bool matches(const Bytes& bytes,const Input& input,const std::string& library,
                        const std::string& file,const Mapping& mapping,const std::string& name) noexcept {
        return !mapping.bold && !mapping.italic && mapping.name==name && library==file &&
               input.first && input.size && input.size==bytes.size() &&
               std::memcmp(input.first,bytes.data(),input.size)==0;
    }
}
