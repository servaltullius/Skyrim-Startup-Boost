#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <span>
#include <vector>

namespace startup::archive {
    using Bytes=std::span<const std::uint8_t>;
    constexpr std::size_t page=4096, headerBytes=36, maxTable=128*1024*1024;
    constexpr std::size_t pageLimit=210000;
    inline std::size_t pages(std::size_t bytes) { return (bytes+page-1)/page; }


    // An optional read-through immediately after each successful hint. The
    // caller owns a separate synchronous file handle, never the game's file.
    struct PageReads {
        std::size_t count{}, bytes{};
        bool failed{};
        // Stop the extra pass before it can consume the hint worker's budget.
        bool overBudget(std::uint64_t micros) const {
            return micros>=4000000 || (count>=4096 && micros>count*100);
        }
        bool allow(std::uint64_t micros) {
            if (overBudget(micros)) failed=true;
            return !failed;
        }
        template<class Stop, class Read>
        void confirm(std::span<const std::uint32_t> targets, std::uint64_t size,
                     Stop stop, Read read) {
            if (failed) return;
            if (!size || size > UINT32_MAX || count>pageLimit || targets.size()>pageLimit-count) {
                failed=true;
                return;
            }
            for (auto index:targets) {
                if (stop()) return;
                const auto offset=page*std::uint64_t(index);
                if (offset>=size) { failed=true; return; }
                const auto length=static_cast<std::size_t>((std::min)(size-offset,std::uint64_t(page)));
                if (read(offset,length)!=length) { failed=true; return; }
                ++count;
                bytes+=length;
            }
        }
    };

    // The default subset matches census.py. No decompression, name lookups or
    // dereferences of a mapped archive. Untrusted offsets are only hints.
    struct Table {
        std::size_t folders{}, entries{}, prefixEnd{}, recordsEnd{}, end{};
        bool compressed{}, embedded{};

        static std::size_t word(Bytes b, std::size_t p) {
            std::uint32_t value{};
            std::memcpy(&value,b.data()+p,sizeof(value));
            return value;
        }
        static Table parse(Bytes b, std::uint64_t size, bool includeEmbedded=false) {
            static_assert(sizeof(std::size_t)>=8);
            if (b.size()<headerBytes || size>0xffffffffULL || std::memcmp(b.data(),"BSA\0",4) ||
                word(b,4)!=105 || word(b,8)!=headerBytes) return {};
            const auto flags=word(b,12);
            if ((flags & 3)!=3 || (flags & ~std::size_t(includeEmbedded ? 0x1bfU : 0xbfU))) return {};
            const auto n=word(b,16), m=word(b,20), dirs=word(b,24), names=word(b,28);
            const auto prefix=headerBytes+n*24, records=prefix+dirs+n+m*16, end=records+names;
            if (n>262144 || m>2000000 || end>size || end>maxTable || dirs<n || names<m) return {};
            return {n,m,prefix,records,end,bool(flags&4),bool(flags&0x100)};
        }
    };

    template<class Cancel>
    bool compressedPages(Bytes table, std::uint64_t size, std::vector<std::uint32_t>& result, Cancel stop,
                         bool includeEmbedded=false) {
        result.clear();
        const Table info=Table::parse(table,size,includeEmbedded);
        if (!info.end || table.size()!=info.end || stop()) return false;
        const auto names=table.subspan(info.recordsEnd);
        if (static_cast<std::size_t>(std::count(names.begin(),names.end(),0))<info.entries) return false;
        // At most one bit per 4 KiB page, even if every record is compressed.
        std::vector<bool> wanted(pages(size));
        std::size_t pos=info.prefixEnd, seen{};
        for (std::size_t i=0; i<info.folders; ++i) {
            if (pos>=info.recordsEnd || !table[pos]) return false;
            const auto n=Table::word(table,headerBytes+i*24+8);
            pos+=1+table[pos];
            if (pos>info.recordsEnd || table[pos-1] || n>(info.recordsEnd-pos)/16) return false;
            for (std::size_t j=0; j<n; ++j, pos+=16, ++seen) {
                if (!(seen%4096) && stop()) return false;
                const auto encoded=Table::word(table,pos+8);
                const auto offset=Table::word(table,pos+12)&0x7fffffffU;
                const auto length=encoded&0x3fffffffU;
                const bool compressed=info.compressed!=bool(encoded&0x40000000U);
                const std::size_t prefix=compressed ? 4u : 0u;
                if (offset+length>size || length<prefix+unsigned(info.embedded)) return false;
                if (!info.embedded && !compressed) continue;
                // An embedded name starts with a one-byte length. Bound its
                // longest possible header by the record, including the four
                // original-size bytes of a compressed member. Only hint pages
                // here. The archive reader still validates every member.
                const auto span=(std::min)(length,prefix+(info.embedded ? 256u : 0u));
                wanted[offset/page]=wanted[(offset+span-1)/page]=true;
            }
        }
        if (pos!=info.recordsEnd || seen!=info.entries || stop()) return false;
        for (auto i=pages(info.end); i<wanted.size(); ++i)
            if (wanted[i]) result.push_back(static_cast<std::uint32_t>(i));
        return true;
    }
}
