#pragma once
#include <Windows.h>
#include <bcrypt.h>
#include <cstdint>
#include <algorithm>
#include <array>
#include <span>
#include <cstring>
#include <vector>
#include <map>
#include <stdexcept>
#include <filesystem>
#include <fstream>
#include <string>
#include <string_view>
#include <utility>

namespace StartupShaders {
    using Byte=unsigned char;
    using Bytes=std::vector<Byte>;
    using View=std::span<const Byte>;
    using Key=std::array<Byte,32>;
    constexpr size_t maxFile=32u<<20, maxBlob=4u<<20, maxCount=1024;
    inline void require(bool ok) {
        if (!ok) throw std::runtime_error("invalid shader cache input");
    }
    inline Key hash(View data) {
        Key out{};
        require(data.size()<=maxFile);
        require(BCryptHash(BCRYPT_SHA256_ALG_HANDLE,nullptr,0,const_cast<Byte*>(data.data()),
                           static_cast<ULONG>(data.size()),out.data(),32)==0);
        return out;
    }
    struct Stream {
        Bytes b;
        void append(const void* src,size_t n) {
            require(n<=maxFile-b.size());
            if (!n) return;
            require(src!=nullptr);
            auto p=static_cast<const Byte*>(src);
            b.insert(b.end(),p,p+n);
        }
        void u32(uint32_t n) { append(&n,4); }
        void field(const void* src,size_t n) {
            require(n<=maxFile);
            u32(static_cast<uint32_t>(n));
            append(src,n);
        }
        void string(const char* text) {
            if (text) field(text,std::strlen(text));
            else u32(UINT32_MAX);
        }
        Key finish() const { return hash(b); }
    };
    struct Record {
        Bytes code, warnings;
        bool operator==(const Record&) const = default;
    };
    using Cache=std::map<Key,Record>;
    inline bool valid(View code) {
        return code.size()>=32 && code.size()<=maxBlob && std::memcmp(code.data(),"DXBC",4)==0;
    }
    inline Bytes encode(const Cache& entries) {
        require(!entries.empty() && entries.size()<=maxCount);
        Stream s;
        s.u32(0x31534353u);
        s.u32(static_cast<uint32_t>(entries.size()));
        for (const auto& [key,r]:entries) {
            require(valid(r.code) && r.warnings.size()<=maxBlob);
            s.append(key.data(),key.size());
            s.field(r.code.data(),r.code.size());
            s.field(r.warnings.data(),r.warnings.size());
        }
        auto sum=s.finish();
        s.append(sum.data(),sum.size());
        return std::move(s.b);
    }
    inline Cache decode(View data) {
        require(data.size()>=40 && data.size()<=maxFile);
        const auto sum=hash(data.first(data.size()-32));
        require(std::ranges::equal(sum,data.last(32)));
        data=data.first(data.size()-32);
        auto take=[&](size_t n) {
            require(n<=data.size());
            auto result=data.first(n);
            data=data.subspan(n);
            return result;
        };
        auto number=[&]() {
            uint32_t v;
            std::memcpy(&v,take(4).data(),4);
            return v;
        };
        auto field=[&]() {
            const auto n=number();
            require(n<=maxBlob);
            auto bytes=take(n);
            return Bytes(bytes.begin(),bytes.end());
        };
        require(number()==0x31534353u);
        auto count=number();
        require(count>0 && count<=maxCount);
        Cache out;
        for (uint32_t i=0;i<count;++i) {
            Key k;
            std::memcpy(k.data(),take(32).data(),32);
            Record r{field(),field()};
            require(valid(r.code) && out.emplace(k,std::move(r)).second);
        }
        require(data.empty());
        return out;
    }
    inline Bytes read(const std::filesystem::path& path) {
        std::ifstream f(path,std::ios::binary|std::ios::ate);
        auto size=f.tellg();
        require(size>0 && size<=static_cast<std::streamoff>(maxFile));
        Bytes result(static_cast<size_t>(size));
        require(bool(f.seekg(0).read(reinterpret_cast<char*>(result.data()),result.size())));
        return result;
    }
    inline bool commit(const std::filesystem::path& path,const Cache& entries) {
        auto bytes=encode(entries);
        static volatile LONG64 sequence=0;
        const auto tick=GetTickCount64();
        const uint32_t seed=GetCurrentProcessId()^static_cast<uint32_t>(tick)^static_cast<uint32_t>(tick>>32);
        const auto parent=path.parent_path();
        constexpr wchar_t hex[]=L"0123456789abcdef";
        std::wstring temp;
        HANDLE h=INVALID_HANDLE_VALUE;
        for (int attempt=0;attempt<64;++attempt) {
            const auto n=static_cast<uint32_t>(InterlockedIncrement64(&sequence));
            const uint32_t tag=(seed^(n*2654435761u))&0xFFFFu;
            wchar_t leaf[6]={L'~',hex[(tag>>12)&15],hex[(tag>>8)&15],hex[(tag>>4)&15],hex[tag&15],L'\0'};
            temp=(parent.empty() ? std::filesystem::path(leaf) : parent/leaf).wstring();
            h=CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
            if (h!=INVALID_HANDLE_VALUE) break;
            if (GetLastError()!=ERROR_FILE_EXISTS) return false;
        }
        if (h==INVALID_HANDLE_VALUE) return false;
        DWORD done=0;
        const bool ok=WriteFile(h,bytes.data(),static_cast<DWORD>(bytes.size()),&done,nullptr) &&
                      done==bytes.size();
        const bool closed=CloseHandle(h);
        if (ok && closed && MoveFileExW(temp.c_str(),path.c_str(),MOVEFILE_REPLACE_EXISTING)) return true;
        DeleteFileW(temp.c_str());
        return false;
    }
}
