#pragma once
#include "../startup/bsaindex/ArchivePages.h"

inline bool testArchivePages() {
    using namespace startup::archive;
    // 1 folder, 2 entries, two NUL-terminated file names.
    std::vector<std::uint8_t> b(36+24+3+32+4);
    auto put=[&](std::size_t off,std::uint32_t n){std::memcpy(b.data()+off,&n,4);};
    std::memcpy(b.data(),"BSA",3);
    put(4,105); put(8,36); put(12,7); put(16,1); put(20,2); put(24,2); put(28,4);
    put(44,2); b[60]=2; b[61]='d';
    put(71,4); put(75,8191); put(87,4); put(91,8192);
    b[95]='a'; b[97]='b';
    std::vector<std::uint32_t> result;
    const auto test=[&](bool cancel=false) {
        return compressedPages(b,16384,result,[=]{return cancel;});
    };
    if (!test() || result!=std::vector<std::uint32_t>{1,2} || test(true) || !result.empty()) return false;
    put(87,0x40000004); put(75,4096);
    if (!test() || result!=std::vector<std::uint32_t>{1}) return false;
    put(12,3);
    if (!test() || result!=std::vector<std::uint32_t>{2}) return false;
    const auto copy=b;
    for (auto [at,value] : std::initializer_list<std::pair<unsigned,unsigned>>{
         {0,0},{4,104},{8,38},{12,0x103},{16,0xffffffff},{20,0xffffffff},
         {24,0xffffffff},{28,0xffffffff},{44,5},{60,0},{60,100},{87,0x40000003},{91,16382}}) {
        put(at,value);
        if (test() || !result.empty()) return false;
        b=copy;
    }
    for (std::size_t n=0; n<b.size(); ++n)
        if (compressedPages(Bytes(b).first(n),16384,result,[]{return false;})) return false;
    const auto embedded=[&]() { return compressedPages(b,16384,result,[]{return false;},true); };
    put(12,0x107); put(71,260); put(75,8192-259); put(87,0x40000001); put(91,16383);
    if (test() || !embedded() || result!=std::vector<std::uint32_t>{1,2,3}) return false;
    put(75,8192-260);
    if (!embedded() || result!=std::vector<std::uint32_t>{1,3}) return false;
    put(71,4);
    if (embedded() || !result.empty()) return false;
    put(71,5); put(75,8192-5);
    if (!embedded() || result!=std::vector<std::uint32_t>{1,3}) return false;
    put(87,0x40000000);
    if (embedded()) return false;
    put(87,0x40000002);
    if (embedded()) return false;
    put(87,0x40000001); put(12,0x147);
    if (embedded()) return false;
    put(12,0x207);
    if (embedded()) return false;
    std::puts("PASS ArchivePrefetch embedded headers: opt-in, boundary, short, unsupported, EOF");
    const std::uint32_t selected[]{1,2};
    unsigned calls{};
    auto read=[&](std::uint64_t at,std::size_t n) {
        ++calls;
        return at==page*calls ? n : std::size_t{};
    };
    PageReads done;
    done.confirm(selected,2*page+3,[]{return false;},read);
    if (done.failed || done.count!=2 || done.bytes!=page+3 || calls!=2) return false;
    PageReads cancelled,partial,oversize,bad;
    calls=0;
    cancelled.confirm(selected,3*page,[&]{return calls==1;},read);
    if (cancelled.failed || cancelled.count!=1 || cancelled.bytes!=page || calls!=1) return false;
    partial.confirm(selected,3*page,[]{return false;},[](auto,auto n){return n-1;});
    partial.confirm(selected,3*page,[]{return false;},read);
    oversize.confirm(selected,UINT64_MAX,[]{return false;},read);
    bad.confirm(selected,page,[]{return false;},read);
    PageReads limited{pageLimit-1};
    limited.confirm(selected,3*page,[]{return false;},read);
    if (!partial.failed || !oversize.failed || !bad.failed || !limited.failed ||
        partial.count || oversize.bytes || bad.bytes || calls!=1) return false;
    PageReads budget{4096};
    if (budget.overBudget(409600) || !budget.overBudget(409601) ||
        done.overBudget(300000) || !done.overBudget(4000000)) return false;
    calls=0;
    PageReads deadline;
    deadline.confirm(selected,3*page,[&]{return !deadline.allow(calls ? 4000000 : 3999999);},read);
    if (calls!=1 || !deadline.failed || deadline.count!=1 || deadline.allow(10)) return false;
    std::puts("PASS ArchivePrefetch reads: end, partial, budget, cancellation, offset and opt-out");
    std::puts("PASS ArchivePrefetch: overlap, boundary, compression, cancellation, malformed and truncated tables");
    return true;
}
