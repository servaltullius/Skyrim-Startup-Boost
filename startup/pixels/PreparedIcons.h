#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <span>
#include <vector>

namespace startup::suite::Images {
    // In-memory only. A run of at least three pixels gets one color and a
    // length. Other pixels are literal blocks. Nothing is persisted to disk.
    struct Icon {
        using Word=std::uint32_t;
        static constexpr Word solid=1u<<31;
        int width{},height{};
        std::vector<Word> data;
        bool pack(int w,int h,std::span<const Word> src) {
            if (w<1 || h<1 || w>2048 || h>2048 || src.size()!=std::size_t(w)*h) return false;
            width=w;
            height=h;
            data.clear();
            const auto size=src.size();
            auto literal=[&](std::size_t start,std::size_t end) {
                if (end==start) return;
                data.push_back(static_cast<Word>(end-start));
                data.insert(data.end(),src.data()+start,src.data()+end);
            };
            std::size_t last{};
            for (std::size_t i=0;i+2<size;) {
                if (src[i]!=src[i+1] || src[i]!=src[i+2]) { ++i; continue; }
                literal(last,i);
                auto j=i+3;
                while (j<size && src[i]==src[j]) ++j;
                data.push_back(solid|static_cast<Word>(j-i));
                data.push_back(src[i]);
                last=i=j;
            }
            literal(last,size);
            return true;
        }
        bool emit(Word* dst,bool compare) const noexcept {
            if (!dst || width<1 || height<1 || width>2048 || height>2048) return false;
            auto remaining=std::size_t(width)*height;
            for (std::size_t pos=0;pos<data.size();) {
                const auto tag=data[pos++],count=tag&~solid;
                if (!count || count>remaining) return false;
                if (tag&solid) {
                    if (pos>=data.size()) return false;
                    const auto color=data[pos++];
                    if (compare) {
                        if (!std::all_of(dst,dst+count,[color](Word v){return v==color;})) return false;
                    } else std::fill_n(dst,count,color);
                } else {
                    if (count>data.size()-pos) return false;
                    if (compare) {
                        if (std::memcmp(dst,data.data()+pos,count*sizeof(Word))) return false;
                    } else std::memcpy(dst,data.data()+pos,count*sizeof(Word));
                    pos+=count;
                }
                remaining-=count;
                dst+=count;
            }
            return remaining==0;
        }
    };
}
