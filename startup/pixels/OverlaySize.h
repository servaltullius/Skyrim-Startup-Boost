#pragma once
#include <cstddef>
#include <cstring>

namespace startup::suite::Images {
    inline bool fits(std::size_t w,std::size_t h) noexcept {
        return w && h && w<=8192 && h<=8192 && w*h<=3840u*2160u;
    }
    struct Extent {
        std::size_t w{},h{};
        bool read(const unsigned char (&header)[29]) noexcept {
            constexpr unsigned char png[]{137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82};
            if (std::memcmp(header,png,sizeof(png)) || header[24]!=8 ||
                header[26] || header[27] || header[28]>1) return false;
            const auto number=[&](int i) {
                return (std::size_t(header[i])<<24) | (header[i+1]<<16) | (header[i+2]<<8) | header[i+3];
            };
            w=number(16);
            h=number(20);
            return fits(w,h);
        }
    };
    struct ValidatedSizes {
        struct Key { std::size_t w,h; unsigned format; };
        Key keys[24]{};
        unsigned count{};
        bool contains(std::size_t w,std::size_t h,unsigned format) const noexcept {
            for (unsigned i=0;i<count;++i)
                if (keys[i].w==w && keys[i].h==h && keys[i].format==format) return true;
            return false;
        }
        void remember(std::size_t w,std::size_t h,unsigned format) noexcept {
            if (count<24 && !contains(w,h,format)) keys[count++]={w,h,format};
        }
    };
}
