#pragma once
#include "MenuFields.h"
#include <Windows.h>
#include <bcrypt.h>
#include <zlib.h>
#include <fstream>
#pragma comment(lib,"bcrypt.lib")

namespace startup::suite::MenuFaces {
    struct Source {
        std::string library;
        std::size_t size;
        const char* sha;
        std::string face;
        const char* canonical{};
        Bytes bytes{};
        bool recompressed{};
        static constexpr std::size_t maxBytes=32u*1024*1024;
        static bool matchesDigest(Bytes& data,const char* expected) {
            unsigned char digest[32]{};
            if (!expected || std::strlen(expected)!=64 ||
                BCryptHash(BCRYPT_SHA256_ALG_HANDLE,nullptr,0,data.data(),static_cast<ULONG>(data.size()),digest,32)!=0)
                return false;
            constexpr char hex[]="0123456789abcdef";
            for (std::size_t i=0;i<32;++i)
                if (expected[2*i]!=hex[digest[i]>>4] || expected[2*i+1]!=hex[digest[i]&15]) return false;
            return true;
        }
        bool valid() {
            recompressed=false;
            if (bytes.empty() || bytes.size()>maxBytes) return false;
            if (bytes.size()==size && matchesDigest(bytes,sha)) return true;
            // Accept an equivalent zlib stream only. Keep signature, version,
            // declared length and every decompressed SWF byte in the digest.
            if (!canonical || bytes.size()<=8 || std::memcmp(bytes.data(),"CWS",3)) return false;
            std::uint32_t total{};
            std::memcpy(&total,bytes.data()+4,4);
            if (total<=8 || total>48u*1024*1024) return false;
            Bytes plain(total);
            std::memcpy(plain.data(),bytes.data(),8);
            uLongf out=total-8;
            auto in=static_cast<uLong>(bytes.size()-8);
            if (uncompress2(plain.data()+8,&out,bytes.data()+8,&in)!=Z_OK ||
                out!=total-8 || in!=bytes.size()-8 || !matchesDigest(plain,canonical)) return false;
            recompressed=true;
            return true;
        }
    };

    // Predict only previously inspected, bounded inputs. Every prediction
    // must still match the entire buffer actually returned by BSResource.
    inline void loadLoose(Source& s) {
        std::ifstream f("Data\\Interface\\"+s.library,std::ios::binary|std::ios::ate);
        if (!f || f.tellg()<=0 || f.tellg()>static_cast<std::streamoff>(Source::maxBytes)) return;
        s.bytes.resize(static_cast<std::size_t>(f.tellg()));
        if (!f.seekg(0).read(reinterpret_cast<char*>(s.bytes.data()),s.bytes.size()) || !s.valid()) s.bytes.clear();
    }

    // Only plain, named v105 members. Compressed or embedded-name archives
    // and all other layouts are left to the game.
    inline bool findMembers(std::span<const unsigned char> table,std::size_t length,
                            std::span<Source> wanted,std::span<std::size_t> offsets,std::span<std::size_t> sizes={}) {
        if ((!sizes.empty() && sizes.size()!=wanted.size()) || table.size()<36 || wanted.size()!=offsets.size()) return false;
        const auto word=[&](std::size_t i) { std::uint32_t x; std::memcpy(&x,table.data()+i,4); return x; };
        if (word(0)!=0x00415342 || word(4)!=105 || word(8)!=36 || word(12)!=3) return false;
        const std::size_t dirs=word(16),files=word(20);
        if (!dirs || dirs>4096 || !files || files>100000) return false;
        std::size_t at=36+24*dirs;
        const auto records=at+dirs+word(24)+16*files;
        auto names=records;
        const auto end=names+word(28);
        if (end>table.size() || end>length) return false;
        std::size_t seen{};
        for (std::size_t i=0;i<dirs;++i) {
            const auto n=word(36+i*24+8);
            if (at>=records || n>files-seen) return false;
            seen+=n;
            const auto size=table[at++];
            if (!size || at+size+16ull*n>records || table[at+size-1]) return false;
            const bool folder=size==10 && !std::memcmp(table.data()+at,"interface",10);
            at+=size;
            for (std::size_t j=0;j<n;++j,at+=16) {
                const auto start=names;
                while (names<end && table[names]) ++names;
                if (names==start || names>=end) return false;
                const std::string_view name(reinterpret_cast<const char*>(table.data()+start),names-start);
                ++names;
                if (!folder) continue;
                for (std::size_t k=0;k<wanted.size();++k) {
                    if (name!=wanted[k].library) continue;
                    const auto pos=word(at+12);
                    const auto bytes=word(at+8);
                    if (offsets[k] || !bytes || bytes>Source::maxBytes || pos<end || pos>length || bytes>length-pos)
                        return false;
                    if (sizes.empty() && bytes!=wanted[k].size) return false;
                    if (!sizes.empty()) sizes[k]=bytes;
                    offsets[k]=pos;
                }
            }
        }
        return seen==files && at==records && names==end;
    }
    inline void loadArchive(std::span<Source> wanted) {
        std::ifstream f("Data\\Skyrim - Interface.bsa",std::ios::binary|std::ios::ate);
        if (!f || f.tellg()<65536) return;
        const auto length=static_cast<std::size_t>(f.tellg());
        Bytes table(65536);
        std::vector<std::size_t> offsets(wanted.size()),sizes(wanted.size());
        if (!f.seekg(0).read(reinterpret_cast<char*>(table.data()),table.size()) ||
            !findMembers(table,length,wanted,offsets,sizes)) return;
        for (std::size_t i=0;i<wanted.size();++i) if (offsets[i]) {
            auto& s=wanted[i];
            s.bytes.resize(sizes[i]);
            if (!f.seekg(offsets[i]).read(reinterpret_cast<char*>(s.bytes.data()),s.bytes.size()) || !s.valid()) s.bytes.clear();
        }
    }
}
