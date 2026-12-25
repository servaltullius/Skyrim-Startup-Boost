#pragma once
#include <algorithm>
#include <charconv>
#include <cstdint>
#include <cstring>
#include <format>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace startup::suite::Images {
    // Wheeler Refined writes both sizes into the tag before it parses the text.
    // They come from the viewBox if one of them is missing or a percentage.
    // Icons are found by the text that is parsed, so any other form of the tag
    // only leaves the icon to Wheeler.
    inline std::string withSize(std::string text) {
        const auto begin=text.find("<svg"),end=text.find('>',begin);
        if (end==text.npos) return text;
        auto tag=text.substr(begin,end-begin);
        const auto value=[&tag](std::string_view name) {
            const std::string_view all(tag);
            for (auto at=all.find(name);at!=all.npos;at=all.find(name,at+1)) {
                const auto rest=all.substr(at+name.size());
                if (!std::string_view(" \t\r\n").contains(all[at-1]) || !rest.starts_with("=\"")) continue;
                if (const auto close=rest.find('"',2);close!=rest.npos) return rest.substr(2,close-2);
            }
            return std::string_view{};
        };
        const auto fixed=[&value](std::string_view name) {
            const auto size=value(name);
            return size.data() && !size.ends_with('%');
        };
        constexpr std::string_view origin="0 0 ";
        const auto box=value("viewBox");
        if ((fixed("width") && fixed("height")) || !box.starts_with(origin)) return text;
        const auto* last=box.data()+box.size();
        int w{},h{};
        const auto wide=std::from_chars(box.data()+origin.size(),last,w);
        if (wide.ec!=std::errc{} || wide.ptr==last || *wide.ptr!=' ') return text;
        const auto high=std::from_chars(wide.ptr+1,last,h);
        if (high.ec!=std::errc{} || high.ptr!=last || w<1 || h<1) return text;
        const auto set=[&tag,&value](std::string_view name,int size) {
            const auto old=value(name);
            if (old.data()) tag.replace(old.data()-tag.data(),old.size(),std::to_string(size));
            else tag.insert(4,std::format(" {}=\"{}\"",name,size));
        };
        set("width",w);
        set("height",h);
        return text.replace(begin,end-begin,tag);
    }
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
