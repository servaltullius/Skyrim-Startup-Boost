// Examine locally stored OAR releases without loading plugin code.
#include "../startup/oar/NameScanSite.h"
#include <cstdio>
#include <vector>
using namespace startup::suite::OarNameScan;

// Offset of a token inside the bytes that a pattern describes.
std::size_t offset(std::string_view text,std::string_view token) {
    return Reader::size(text.substr(0,text.find(token)));
}
unsigned uses(const Form& form,char name) {
    unsigned n{};
    for (auto text:{form.setup,form.round})
        for (std::size_t i=0;i<text.size();i+=3) n+=std::string_view("@=+.:").contains(text[i]) && text[i+1]==name;
    return n;
}

int check(HMODULE mod, Loop expected) {
    const auto reader=Reader::inspect(mod,false);
    auto s=reader.find();
    if (!s || (expected!=Loop::none && s.loop!=expected)) {
        std::printf("not matched: sections=%d imports=%d loops=%d\n",reader.base!=0,
                    reader.length!=0 && reader.compare!=0,static_cast<int>(s.loop));
        return 11;
    }
    const auto& form=forms[static_cast<int>(s.loop)-1];
    if (form.loop!=s.loop) return 10;
    const auto p=s.after-reader.base-16;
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
    // Locate the setup as the code before the last alignment NOPs.
    const auto setup=Reader::size(form.setup);
    std::size_t h{};
    for (std::size_t n=0;n<=15;++n) {
        Reader::Names names;
        if (reader.pattern(p-setup-n,form.setup,names)) h=p-setup-n;
    }
    if (!h) return 25;
    unsigned mutations{};
    for (auto [at,text]:{std::pair{h,form.setup},std::pair{p,form.round}}) {
        for (std::size_t i=0;i<text.size();i+=3) {
            // An unchecked byte, and a value that no second use confirms: the
            // limit setting's page, its exit and the exit on an equal path.
            if (text[i]=='?' || text[i]==':' || (text[i]=='@' && text[i+1]=='l') ||
                (text[i+1]=='m' && uses(form,'m')==1)) continue;
            const auto byte=at+Reader::size(text.substr(0,i));
            copy[byte]^=1;
            if (alt.find()) { std::printf("accepted mutation: %.*s at %zu\n",3,text.data()+i,byte-p);return 14; }
            copy[byte]^=1;
            ++mutations;
        }
    }
    copy[s.getter-reader.base+6]^=1;
    if (alt.find()) return 15;
    copy[s.getter-reader.base+6]^=1;
    std::swap(alt.length,alt.compare);
    if (alt.find()) return 16;
    std::swap(alt.length,alt.compare);
    alt.length=0;
    if (bool(alt.find())!=(uses(form,'s')==0)) return 26;
    alt.length=reader.length;
    // Shift the setup one byte forward, replace alignment by NOPs,
    // and preserve the exact empty-array exit and loop back edge.
    const auto exit=h+offset(form.setup,"+e");
    if (h+setup==p) return 27;
    std::memmove(copy.data()+h+1,copy.data()+h,setup);
    copy[h]=0x90;
    --copy[exit+1];
    std::fill(copy.begin()+h+1+setup,copy.begin()+p,static_cast<unsigned char>(0x90));
    if (!alt.find()) return 19;
    if (h+1+setup<p) {
        copy[p-1]=0xcc;
        if (alt.find()) return 20;
        copy[p-1]=0x90;
    }
    ++copy[exit+1];
    if (alt.find()) return 21;
    std::memcpy(copy.data()+h,reader.data.data()+h,p-h);
    // A consistent relocation of the query's local slot remains supported.
    for (std::size_t i=0;i<form.setup.size();i+=3)
        if (form.setup[i]=='.') copy[h+Reader::size(form.setup.substr(0,i))]+=8;
    if (!alt.find()) return 17;
    // The two halves of the query lie eight bytes apart as signed offsets.
    std::size_t halves[2]{};
    for (std::size_t i=0,n=0;i<form.setup.size();i+=3)
        if (form.setup[i]=='.') {
            if (form.setup[i+1]=='b') halves[1]=h+Reader::size(form.setup.substr(0,i));
            else if (!n++) halves[0]=h+Reader::size(form.setup.substr(0,i));
        }
    const auto place=[&](unsigned char a,unsigned char b) {
        for (std::size_t i=0;i<form.setup.size();i+=3)
            if (form.setup[i]=='.') copy[h+Reader::size(form.setup.substr(0,i))]=form.setup[i+1]=='b' ? b : a;
        return bool(alt.find());
    };
    if (!halves[0] || !halves[1]) return 28;
    if (!place(0x70,0x78) || !place(0xe8,0xf0) || place(0x78,0x80) || place(0x70,0x80) || !place(0x70,0x78)) return 29;
    rows.push_back(rows.front());
    alt.functions=rows;
    if (alt.find()) return 18;
    std::printf("PASS OAR access form %s: original, moved local, realigned loop, %u rejected mutations, duplicate rejection\n",
                name(s.loop),mutations);
    return 0;
}

// The first two images are 3.0.2 and 3.2.1. Any further one must match a form.
int wmain(int argc,wchar_t** argv) {
    if (argc<3) return 1;
    for (int i=1;i<argc;++i) {
        const auto file=CreateFileW(argv[i],GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                                    nullptr,OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL,nullptr);
        if (file==INVALID_HANDLE_VALUE) return 2;
        const auto map=CreateFileMappingW(file,nullptr,PAGE_READONLY|SEC_IMAGE_NO_EXECUTE,0,0,nullptr);
        CloseHandle(file);
        if (!map) return 3;
        const auto base=MapViewOfFile(map,FILE_MAP_READ,0,0,0);
        CloseHandle(map);
        if (!base) return 4;
        const auto rc=check(static_cast<HMODULE>(base),i==1?Loop::bx:i==2?Loop::di:Loop::none);
        if (!UnmapViewOfFile(base)) return 5;
        if (rc) return rc;
    }
    return 0;
}
