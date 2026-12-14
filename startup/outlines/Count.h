#pragma once
#include <array>
#include <cstdint>
#include <span>
#include <cstring>

namespace startup::outlines {
using Byte=std::uint8_t;
using UInt=std::uint32_t;
using Bytes=std::span<const Byte>;
constexpr UInt maxSize=8192;
constexpr UInt maxPaths=128;
struct Run { UInt begin,last,end,edges; };
struct Plan {
    std::array<Run,maxPaths> segments;
    UInt paths{},records{},edges{},endBit{},straight{};
    UInt collapsed() const noexcept { return edges-paths; }
    void reset() noexcept {paths=records=edges=endBit=straight=0;}
};
// This cursor never reads beyond the shape. All reads are MSB first with at most 6 bits.
struct Bits {
    Bytes data;
    UInt pos;
    bool take(UInt n,UInt& value) noexcept {
        if(n>6||n==0||pos+n>data.size()*8)return false;
        auto at=pos/8;
        const auto e=(pos&7u)+n;
        UInt word=UInt(data[at])<<8;
        if(e>8)word|=data[at+1];
        value=(word>>(16-e)) & ((1u<<n)-1);
        pos+=n;
        return true;
    }
    bool skip(UInt n) noexcept {
        if(n>data.size()*8-pos)return false;
        pos+=n;
        return true;
    }
};
// SWF glyphs in DefineFont2/DefineFont3 only. Count non-empty sequences
// of straight/curved edges between style records. Do not change shape bytes.
// New styles, line styles, invalid padding and ambiguous records require
// the engine's complete reader. No geometry or game pointers are retained.
inline bool inspect(Bytes bytes,Plan& out) noexcept {
    out.reset();
    if(bytes.size()<2 || bytes.size()>maxSize || (bytes[0]&15)!=0)return false;
    const UInt fill=bytes[0]>>4;
    if(fill<1||fill>4)return false;
    Bits bits{bytes,8};
    bool pending=false;
    for(;;) {
        UInt field;
        const UInt start=bits.pos;
        if(!bits.take(6,field))return false;
        ++out.records;
        if(field&32u){
            const UInt n=(field&15u)+2;
            if(field&16u){
                ++out.straight;
                UInt general;
                if(!bits.take(1,general) || !bits.skip(general?2*n:n+1))return false;
            }else if(!bits.skip(4*n))return false;
            if(!pending) {
                if(out.paths==maxPaths)return false;
                out.segments[out.paths++]={start,start,bits.pos,1};
                pending=true;
            }else {
                auto& line=out.segments[out.paths-1];
                line.last=start;
                line.end=bits.pos;
                ++line.edges;
            }
            ++out.edges;
            continue;
        }
        if(!field) {
            out.endBit=bits.pos;
            UInt padding{};
            const auto tail=static_cast<UInt>(bytes.size()*8)-bits.pos;
            if(tail>7)return false;
            if(tail && (bytes.back()&((1u<<tail)-1))!=padding)return false;
            return out.paths>0 && out.edges>=out.paths;
        }
        if(field&24u)return false;
        pending=false;
        if(field&1u){
            UInt n;
            if(!bits.take(5,n)||!n||!bits.skip(2*n))return false;
        }
        if((field&2u)&&!bits.skip(fill))return false;
        if((field&4u)&&!bits.skip(fill))return false;
    }
}
struct Cursor {
    UInt consumed{};
    Byte pending{},left{};
    static Cursor at(Bytes bytes,UInt pos) noexcept {
        const auto count=(pos+7u)/8u;
        const auto left=count*8-pos;
        if(!count||count>bytes.size())return {};
        return {count,Byte(bytes[count-1]&((1u<<left)-1u)),Byte(left)};
    }
    bool valid(Bytes bytes) const noexcept {
        return consumed<=bytes.size() && consumed>0 && left<8 &&
            (!left || pending==(bytes[consumed-1]&((1u<<left)-1u)));
    }
    UInt position() const noexcept{return consumed*8u-left;}
};
struct Header {
    UInt width{},length{},flags{};
    static Header forTag(UInt n,UInt tag) noexcept {
        if(n<2||n>maxSize || !(tag==22||tag==48||tag==75))return {};
        const UInt width=n+9u<256u?1:2;
        return {width,n+3u+width,4u|((width-1u)<<3)};
    }
    // Read little endian length and path count descriptors only if the
    // original allocator's recorded extent contains the entire layout.
    bool match(Bytes full,UInt n,UInt paths) const noexcept {
        if(!width||full.size()<length || n+3u+width!=length||full[0]!=flags)return false;
        UInt sz=full[1];
        if(width==2)sz|=UInt(full[2])<<8;
        return sz==length && full[length-2]==1 && full[length-1]==paths;
    }
};
} // namespace startup::outlines
