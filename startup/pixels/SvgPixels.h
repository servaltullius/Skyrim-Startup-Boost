#pragma once
#include <emmintrin.h>
#include <bit>
#include <cstdint>
#include <cstring>
#include <cstddef>
#include <vector>

// Exact integer operations for tightly packed RGBA rows and arbitrary positive padding.
// A 32-bit mask covers 32 pixels. Only translucent or edge pixels need scalar division.
namespace startup::pixels {
    using Byte=std::uint8_t;
    struct Rows {
        std::vector<std::uint32_t> occupied;
        void prepare(int w,int h) { occupied.resize(static_cast<std::size_t>((w+31)/32)*h); }
    };
    inline bool acceptable(int w,int h,int pitch) noexcept {
        return w>0 && h>0 && w<=8192 && h<=8192 && pitch>=4*w && pitch<=65536;
    }
    inline void restoreRGB(Byte* p) noexcept {
        const auto a=p[3];
        if (a && a!=255) {
            for (int k=0;k<3;++k) p[k]=static_cast<Byte>(unsigned(p[k])*255/a);
        }
    }
    inline void neighboring(Byte* p,int x,int y,int w,int h,int pitch) noexcept {
        unsigned rgb[3]{}, count=0;
        auto take=[&](int delta) {
            const auto* q=p+delta;
            if (q[3]) {
                for (int c=0;c<3;++c) rgb[c]+=q[c];
                ++count;
            }
        };
        // Preserve the two strict border conditions used by the tested renderer.
        if (x>=2) take(-4);
        if (x+1<w) take(4);
        if (y>=2) take(-pitch);
        if (y+1<h) take(pitch);
        if (count) for (int c=0;c<3;++c) p[c]=static_cast<Byte>(rgb[c]/count);
    }
    inline unsigned mask(__m128i x) noexcept {
        return static_cast<unsigned>(_mm_movemask_ps(_mm_castsi128_ps(x)));
    }
    inline void unpremultiply(Byte* dst,int w,int h,int pitch,Rows& rows) {
        rows.prepare(w,h);
        const int groups=(w+31)/32;
        const auto zero=_mm_setzero_si128(), opaque=_mm_set1_epi32(255);
        for (int y=0;y<h;++y) {
            auto* row=dst+y*pitch;
            auto* bits=rows.occupied.data()+y*groups;
            for (int g=0;g<groups;++g) {
                const int x=g*32, size=(w-x<32?w-x:32);
                auto* p=row+4*x;
                std::uint32_t filled=0, partial=0;
                int j=0;
                for (;j+4<=size;j+=4) {
                    const auto a=_mm_srli_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i*>(p+4*j)),24);
                    const auto present=mask(_mm_cmpgt_epi32(a,zero));
                    filled|=present<<j;
                    partial|=(present & ~mask(_mm_cmpeq_epi32(a,opaque)))<<j;
                }
                for (;j<size;++j) {
                    if (p[4*j+3]) filled|=1u<<j;
                    restoreRGB(p+4*j);
                }
                bits[g]=filled;
                while (partial) {
                    restoreRGB(p+4*std::countr_zero(partial));
                    partial&=partial-1;
                }
            }
        }
        for (int y=0;y<h;++y) {
            const auto* bits=rows.occupied.data()+y*groups;
            auto* row=dst+y*pitch;
            for (int g=0;g<groups;++g) {
                const auto v=bits[g];
                if (v==0xffffffffu) continue;
                auto adjacent=(v<<1)|(v>>1);
                if (g) adjacent|=bits[g-1]>>31;
                if (g+1<groups) adjacent|=bits[g+1]<<31;
                if (y>=2) adjacent|=bits[g-groups];
                if (y+1<h) adjacent|=bits[g+groups];
                adjacent&=~v;
                while (adjacent) {
                    const int x=g*32+std::countr_zero(adjacent);
                    if (x<w) neighboring(row+4*x,x,y,w,h,pitch);
                    adjacent&=adjacent-1;
                }
            }
        }
    }

    inline __m128i product(__m128i a,__m128i b) noexcept {
        // floor(x/255) for every possible product 0..65025.
        return _mm_mulhi_epu16(_mm_add_epi16(_mm_mullo_epi16(a,b),_mm_set1_epi16(1)),
                               _mm_set1_epi16(257));
    }
    inline __m128i mix(__m128i rgba,__m128i dst,__m128i alpha) noexcept {
        return _mm_add_epi16(product(rgba,alpha),product(dst,_mm_sub_epi16(_mm_set1_epi16(255),alpha)));
    }
    inline void solid(Byte* dst,int count,const Byte* coverage,std::uint32_t color) noexcept {
        const auto zero=_mm_setzero_si128();
        const auto source=_mm_set1_epi32(static_cast<int>(color|0xff000000u));
        const auto rgba=_mm_unpacklo_epi8(source,zero);
        const unsigned opacity=color>>24;
        const auto alpha=_mm_set1_epi16(static_cast<short>(opacity));
        int j=0;
        for (;j+4<=count;j+=4) {
            unsigned bits{};
            std::memcpy(&bits,coverage+j,4);
            if (!bits) continue;
            auto p=reinterpret_cast<__m128i*>(dst+4*j);
            if (opacity==255 && bits==0xffffffffu) {
                _mm_storeu_si128(p,source);
                continue;
            }
            const auto a=product(_mm_unpacklo_epi8(_mm_cvtsi32_si128(static_cast<int>(bits)),zero),alpha);
            const auto aa=_mm_unpacklo_epi16(a,a);
            const auto d=_mm_loadu_si128(p);
            const auto lo=mix(rgba,_mm_unpacklo_epi8(d,zero),_mm_unpacklo_epi32(aa,aa));
            const auto hi=mix(rgba,_mm_unpackhi_epi8(d,zero),_mm_unpackhi_epi32(aa,aa));
            _mm_storeu_si128(p,_mm_packus_epi16(lo,hi));
        }
        for (;j<count;++j) {
            const auto a=coverage[j]*opacity/255u;
            for (int c=0;c<4;++c) {
                auto& value=dst[j*4+c];
                const auto channel=c==3?255u:(color>>(c*8))&255u;
                value=static_cast<Byte>(a*channel/255u+(255u-a)*value/255u);
            }
        }
    }
}
