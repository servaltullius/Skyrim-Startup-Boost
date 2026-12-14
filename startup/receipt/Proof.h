// A record of an independent comparison. Nothing returned from a previous
// process is ever used as a game object, plugin path, cell ID, or string.
#pragma once
#include <windows.h>
#include <bcrypt.h>
#include <algorithm>
#include <cstring>
#include <string_view>
#include <array>
#include <cstdint>
#include <charconv>
#include <filesystem>
#include <fstream>
#include <optional>
#include <string>
#include <vector>

namespace startup::receipt {
using Byte=unsigned char;
using Digest=std::array<Byte,32>;
using SV=std::string_view;
inline constexpr unsigned group=64, maxFiles=8192, renewal=16;
inline constexpr unsigned costly=4u<<20;
inline constexpr SV prefix="] CellReceipt1 ";
inline constexpr SV completed="] No errors or warnings detected.";
inline constexpr SV ready="] OK: Modex API Ready.";

inline bool valid(const Digest& d) noexcept {
    for(auto b:d)if(b)return true;
    return false;
}
inline Digest hash(const void* data,std::size_t n) noexcept {
    Digest out{};
    if(!data || n>0xffffffffu ||
        ::BCryptHash(BCRYPT_SHA256_ALG_HANDLE,nullptr,0,
            static_cast<PUCHAR>(const_cast<void*>(data)),static_cast<ULONG>(n),
            out.data(),static_cast<ULONG>(out.size()))!=0)return {};
    return out;
}
inline Digest hash(SV text) noexcept {return hash(text.data(),text.size());}
inline std::string hex(const Digest& data) {
    constexpr char digits[]="0123456789abcdef";
    std::string out(64,'0');
    for(unsigned i=0;i<32;++i){
        out[2*i]=digits[data[i]>>4];
        out[2*i+1]=digits[data[i]&15];
    }
    return out;
}
inline Digest decode(SV input) noexcept {
    Digest out{};
    if(input.size()!=64)return {};
    for(std::size_t i=0;i<64;++i){
        char c=input[i];
        int n=(c>='0'&&c<='9')?c-'0':(c>='a'&&c<='f')?10+c-'a':-1;
        if(n<0)return {};
        out[i/2]=static_cast<Byte>(out[i/2]*16+n);
    }
    return out;
}

// Length-delimited, little-endian fields. Reject oversize input instead of
// accepting a comparison made against a truncated representation.
struct Fields {
    static constexpr std::size_t limit=32u<<20;
    std::vector<Byte> bytes;
    bool ok{true};
    void append(const void* data,std::size_t n) {
        if(!ok||!n)return;
        if(!data||n>limit-bytes.size()){ok=false;return;}
        auto at=bytes.size();
        bytes.resize(at+n);
        std::memcpy(bytes.data()+at,data,n);
    }
    void number(std::uint32_t x) {append(&x,sizeof x);}
    void text(SV t) {
        if(t.size()>limit){ok=false;return;}
        number(static_cast<std::uint32_t>(t.size()));
        append(t.data(),t.size());
    }
    void digest(const Digest& d) {
        if(!valid(d))ok=false;
        append(d.data(),d.size());
    }
    Digest finish() const noexcept {return ok&&!bytes.empty()?hash(bytes.data(),bytes.size()):Digest{};}
};

inline unsigned flags() noexcept {
    auto regular=[](const wchar_t* name){
        auto attr=::GetFileAttributesW(name);
        if(attr==INVALID_FILE_ATTRIBUTES){
            auto err=::GetLastError();
            return err==ERROR_FILE_NOT_FOUND||err==ERROR_PATH_NOT_FOUND?0:-1;
        }
        return attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_OFFLINE)?-1:1;
    };
    int audit=regular(L"Data\\SKSE\\Plugins\\SkyrimStartupProof.audit");
    int fast=regular(L"Data\\SKSE\\Plugins\\SkyrimStartupProof.fast");
    return audit==0&&fast==1?2:audit==0&&fast==0?0:1;
}

struct Book {
    Digest inputs{};
    unsigned age{};
    std::uint64_t sequence{}, map{};
    std::array<Digest,maxFiles/group> samples{};
    bool usable(const Digest& d) const noexcept {return valid(d)&&inputs==d && age<renewal;}
    bool known(unsigned file,const Digest& d) const noexcept {
        return file && file<=maxFiles && file%group==1 && valid(d) && d==samples[(file-1)/group];
    }
    std::string encode() const {
        if(!valid(inputs)||age>renewal)return {};
        std::string s=hex(inputs)+" "+std::to_string(age)+" "+std::to_string(sequence)+" "+std::to_string(map);
        for(unsigned i=0;i<samples.size();++i)
            if(valid(samples[i]))s+=" "+std::to_string(i+1)+" "+hex(samples[i]);
        auto seal=hash(s);
        return valid(seal)?s+" "+hex(seal):std::string{};
    }
};

inline bool pop(SV& view,SV& field) noexcept {
    auto n=view.find(' ');
    if(n==0||view.empty())return false;
    field=view.substr(0,n);
    view=n==SV::npos?SV{}:view.substr(n+1);
    return !field.empty();
}
template<class N> inline bool number(SV& view,N& out) noexcept {
    SV field;
    if(!pop(view,field)||(field.size()>1&&field[0]=='0'))return false;
    const auto end=field.data()+field.size();
    auto result=std::from_chars(field.data(),end,out);
    return result.ec==std::errc{}&&result.ptr==end;
}

inline Book parse(SV s) noexcept {
    if(s.size()<135 || s.size()>12000 || s[s.size()-65]!=' ')return {};
    auto seal=decode(s.substr(s.size()-64));
    s.remove_suffix(65);
    if(s.back()==' '||!valid(seal)||hash(s)!=seal)return {};
    Book out;
    SV field;
    if(!pop(s,field)||!valid(out.inputs=decode(field))||
       !number(s,out.age) || out.age>renewal || !number(s,out.sequence)||!number(s,out.map))return {};
    unsigned previous=0;
    while(!s.empty()){
        unsigned slot{};
        if(!number(s,slot)||slot<=previous||slot>out.samples.size()||
           !pop(s,field)||!valid(out.samples[slot-1]=decode(field)))return {};
        previous=slot;
    }
    return out;
}
inline Book logbook(SV contents) noexcept {
    if(contents.empty()||contents.size()>1u<<20||contents.back()!='\n'||contents.find('\0')!=SV::npos)return {};
    auto b=contents.find(prefix);
    if(b==SV::npos || contents.find(prefix,b+1)!=SV::npos)return {};
    b+=prefix.size();
    auto e=contents.find_first_of("\r\n",b);
    auto after=contents.find(ready,e);
    if(e==SV::npos||after==SV::npos||contents.find(completed,after)==SV::npos)return {};
    return parse(contents.substr(b,e-b));
}

inline Book& previous() noexcept {static Book value;return value;}
inline void capture(const std::filesystem::path& path) noexcept {
    previous()={};
    try {
        auto attr=::GetFileAttributesW(path.c_str());
        if(attr==INVALID_FILE_ATTRIBUTES || (attr&(FILE_ATTRIBUTE_DIRECTORY|FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_OFFLINE)))return;
        std::ifstream log(path,std::ios::binary|std::ios::ate);
        const auto n=log.tellg();
        if(!log||n<=0||n>1<<20)return;
        std::string data(static_cast<std::size_t>(n),'\0');
        log.seekg(0);
        if(log.read(data.data(),static_cast<std::streamsize>(data.size()))&&log.peek()==std::char_traits<char>::eof())
            previous()=logbook(data);
    }catch(...){}
}

struct File {
    std::uint32_t bytes{}, items{};
};
// Retain the baseline number of fresh file inspections. When the old
// position is expensive, prefer another nonempty file in the SAME block.
// Use one-based ordinals only for the external file protocol.
inline unsigned alternative(const std::vector<File>& files,unsigned pos) noexcept {
    if(!pos||pos>maxFiles||pos>files.size()||pos%group!=1||files[pos-1].bytes<costly)return 0;
    unsigned end=(std::min)(pos+group-1,static_cast<unsigned>(files.size()));
    unsigned selected=0,items=0;
    for(unsigned i=pos+1;i<=end;++i){
        auto f=files[i-1];
        if(f.bytes>0&&f.bytes<costly&&f.items>items){selected=i;items=f.items;}
    }
    return selected;
}
} // namespace startup::receipt
