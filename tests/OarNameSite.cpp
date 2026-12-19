// Examine both locally installed OAR releases without loading plugin code.
#include "../startup/oar/NameScanSite.h"
#include <cstdio>
#include <vector>
using namespace startup::suite::OarNameScan;

int check(HMODULE mod, Loop expected) {
    const auto reader=Reader::inspect(mod,false);
    auto s=reader.find();
    if (s.loop!=expected) {
        std::printf("not matched: sections=%d imports=%d loops=%d\n",reader.base!=0,
                    reader.length!=0 && reader.compare!=0,static_cast<int>(s.loop));
        return 11;
    }
    const auto p=s.after-reader.base-16;
    const bool di=s.loop==Loop::di;
    std::vector<unsigned char> copy(reader.data.size());
    for (auto region:{reader.code,reader.constants})
        std::memcpy(copy.data()+region.begin,reader.data.data()+region.begin,region.end-region.begin);
    Reader alt=reader;
    alt.data=copy;
    std::vector<RUNTIME_FUNCTION> rows;
    for (auto f:reader.functions) if (f.BeginAddress<=p && f.EndAddress>p) rows.push_back(f);
    if (rows.size()!=1) return 12;
    alt.functions=rows;
    if (alt.find().getter!=s.getter) return 13;
    bool moved=false;
    for (auto i=rows.front().BeginAddress;i+7<=rows.front().EndAddress;++i) {
        if (!alt.is(i,{0x48,0x8d,0x05}) || !alt.literal(i,"array filled to the max! not adding")) continue;
        copy[i]=0x4c;
        copy[i+2]=0x15;
        if (!alt.find()) return 22;
        copy[i+2]=0x12;
        if (alt.find()) return 23;
        copy[i]=0x48;
        copy[i+2]=0x05;
        moved=true;
    }
    if (!moved) return 24;
    for (int delta:{di?-11:-24,di?-10:-23,di?-7:-20,di?-3:-16,-18,-14,-10,-4,0,2,5,6,9,11,13,16,18,22,24,29,31,33,35,41,42,44,47,49,54,57,60,63,65,70,73,78,80,di?99:84}) {
        copy[p+delta]^=1;
        if (alt.find()) { std::printf("accepted mutation: %d\n",delta);return 14; }
        copy[p+delta]^=1;
    }
    copy[s.getter-reader.base+6]^=1;
    if (alt.find()) return 15;
    copy[s.getter-reader.base+6]^=1;
    std::swap(alt.length,alt.compare);
    if (alt.find()) return 16;
    std::swap(alt.length,alt.compare);
    // Shift the setup one byte forward, replace alignment by NOPs,
    // and preserve the exact empty-array exit and loop back edge.
    const auto h=p-(di?35:49);
    const auto next=p-(di?19:32);
    std::memmove(copy.data()+h+1,copy.data()+h,next+17-h);
    copy[h]=0x90;
    --copy[next];
    std::fill(copy.begin()+next+18,copy.begin()+p,static_cast<unsigned char>(0x90));
    if (!alt.find()) return 19;
    copy[p-1]=0xcc;
    if (alt.find()) return 20;
    copy[p-1]=0x90;
    ++copy[next];
    if (alt.find()) return 21;
    std::memcpy(copy.data()+h,reader.data.data()+h,p-h);
    // A consistent relocation of the query's local slot remains supported.
    auto offset=p-(di?19:32);
    for (auto i:{8,12,16}) copy[offset+i]+=8;
    if (!alt.find()) return 17;
    rows.push_back(rows.front());
    alt.functions=rows;
    if (alt.find()) return 18;
    std::printf("PASS OAR access form %s: original, moved local, realigned loop, mutation rejection, duplicate rejection\n",
                di ? "DI" : "BX");
    return 0;
}

int wmain(int argc,wchar_t** argv) {
    if (argc!=3) return 1;
    for (int i=1;i<=2;++i) {
        const auto file=CreateFileW(argv[i],GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                                    nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) return 2;
        const auto map=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
        CloseHandle(file);
        if (!map) return 3;
        const auto base=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
        CloseHandle(map);
        if (!base) return 4;
        const auto rc=check(static_cast<HMODULE>(base),i==1?Loop::bx:Loop::di);
        if (!UnmapViewOfFile(base)) return 5;
        if (rc) return rc;
    }
    return 0;
}
