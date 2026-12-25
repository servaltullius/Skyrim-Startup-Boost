#include "../startup/suite/RaceProbeSite.h"
#include <fstream>
#include <vector>
#include <cstdio>
using namespace startup::suite::RaceModelProbe;

// Offline developer check. Only the local files supplied on the command
// line are read. Neither DLL is loaded and their code is never executed.
enum class Build { none, msvc, clang, older };
struct File {
    IMAGE_NT_HEADERS64 nt{};
    std::vector<IMAGE_SECTION_HEADER> sections;
    std::vector<unsigned char> data;
    int error{};
};
File load(const wchar_t* path) {
    File f;
    std::ifstream input(path,std::ios::binary);
    if (!input) { f.error=1; return f; }
    IMAGE_DOS_HEADER dos{};
    input.read(reinterpret_cast<char*>(&dos),sizeof(dos));
    input.seekg(dos.e_lfanew);
    input.read(reinterpret_cast<char*>(&f.nt),sizeof(f.nt));
    if (!input || dos.e_magic!=IMAGE_DOS_SIGNATURE || f.nt.Signature!=IMAGE_NT_SIGNATURE ||
        f.nt.FileHeader.Machine!=IMAGE_FILE_MACHINE_AMD64 || f.nt.OptionalHeader.SizeOfImage>256*1024*1024 ||
        f.nt.FileHeader.NumberOfSections>96) { f.error=2; return f; }
    f.sections.resize(f.nt.FileHeader.NumberOfSections);
    input.read(reinterpret_cast<char*>(f.sections.data()),f.sections.size()*sizeof(f.sections[0]));
    f.data.resize(f.nt.OptionalHeader.SizeOfImage);
    for (auto& s:f.sections) {
        const std::size_t p=s.VirtualAddress;
        if (p+s.Misc.VirtualSize>f.data.size() || p+s.SizeOfRawData>f.data.size()) { f.error=3; return f; }
        input.seekg(s.PointerToRawData);
        input.read(reinterpret_cast<char*>(f.data.data()+p),s.SizeOfRawData);
        if (!input) { f.error=4; return f; }
    }
    return f;
}
int check(const wchar_t* path, Build expected) {
    auto file=load(path);
    if (file.error) return file.error;
    auto& data=file.data;
    Image image{{data,{},{},{},file.nt.OptionalHeader.ImageBase}};
    for (auto& s:file.sections) {
        const std::size_t p=s.VirtualAddress, end=p+s.Misc.VirtualSize;
        if (!std::memcmp(s.Name,".text\0\0",8)) image.code={p,end};
        if (!std::memcmp(s.Name,".rdata\0",8)) image.constants={p,end};
    }
    const auto& dir=file.nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXCEPTION];
    if (!dir.Size || dir.Size%sizeof(RUNTIME_FUNCTION) ||
        std::size_t(dir.VirtualAddress)+dir.Size>data.size()) return 5;
    std::vector<RUNTIME_FUNCTION> rows(dir.Size/sizeof(RUNTIME_FUNCTION));
    std::memcpy(rows.data(),data.data()+dir.VirtualAddress,dir.Size);
    image.functions=rows;
    const auto site=image.find();
    if (bool(site)!=(expected!=Build::none)) return 6;
    if (!site) return 0;
    const bool clang=expected==Build::clang, old=expected==Build::older;
    const auto p=site.afterCtor-image.base-(clang?16:13);
    const auto ctor=site.ctor-image.base, dtor=site.dtor-image.base;
    const auto last=site.afterDtor[1]-image.base;
    if (site.closes(site.afterCtor) || !site.closes(site.afterDtor[0]) || !site.closes(site.afterDtor[1]) ||
        clang==(site.afterDtor[0]==site.afterDtor[1])) return 13;
    // The earlier builds are described by patterns, which name their addresses.
    const Older* form{};
    Image::Names open, close;
    if (old) {
        for (const auto& candidate:older)
            if (image.pattern(ctor,candidate.ctor,open)) { form=&candidate; break; }
        if (!form || !image.pattern(dtor,form->dtor,close)) return 15;
    }
    const auto init=old?0:image.relative(clang?ctor+19:ctor+24);
    const auto table=old?open['t']:image.relative(clang?init+0x26:ctor+31);
    const auto good=image.read<std::uintptr_t>(table+8)-image.base;
    // Every byte of the expression, both stream functions and the good() slot
    // matters. Changing one must prevent any intervention, even when all log
    // strings still match. The listed ranges are the only ones that hold an
    // address or a frame slot which the match itself does not pin.
    struct Range { std::size_t at, size; };
    std::vector<Range> parts;
    if (old) {
        parts={{p,Image::size(form->expression)},{ctor,Image::size(form->ctor)},{dtor,Image::size(form->dtor)},
               {open['b'],28},{close['b'],11},{close['g'],42},{good,9},{table+8,8}};
        if (!form->guarded) parts.insert(parts.end(),{{open['i'],24},{close['i'],24}});
    }
    const std::vector<Range> covered=old ? parts : clang
        ? std::vector<Range>{{p,64},{last-9,11},{ctor,19},{good,9},{init,0xd4},{dtor,0xcf},{table+8,8},
                             {image.relative(init+0x1f),29}}
        : std::vector<Range>{{p,89},{ctor,43},{good,9},{init,83},{dtor,89},{table+8,8}};
    const std::vector<Range> unpinned=old
        // The local of the resource path and the frame slot of the cleanup flag.
        ? std::vector<Range>{{p+3,1},{p+20,1}}
        : clang
        // The local of the resource path. The hook checks the path itself.
        // The vtable of the base class, replaced by the next instruction.
        ? std::vector<Range>{{p+7,1},{image.relative(init+0x1f)+6,4}}
        // The same local, the frame slot of the cleanup flag, and the calls to
        // the base class, the game and the release helper.
        : std::vector<Range>{{p+3,1},{p+22,1},{init+22,4},{init+64,4},{dtor+24,4},{dtor+42,4},{dtor+85,4}};
    unsigned refused{};
    for (const auto& r:covered) for (auto at=r.at; at<r.at+r.size; ++at) {
        bool skip{};
        for (const auto& o:unpinned) skip|=at>=o.at && at<o.at+o.size;
        if (skip) continue;
        for (unsigned char bit:{1,8}) {
            data[at]^=bit;
            const bool accepted=bool(image.find());
            data[at]^=bit;
            if (accepted) { std::printf("unchecked byte %zx+%zu bit %u\n",r.at,at-r.at,unsigned(bit)); return 7; }
            ++refused;
        }
    }
    // The prefix must reach the append in the register of that compiler.
    unsigned prefixes{};
    for (const auto& row:image.functions) if (p>=row.BeginAddress && p<row.EndAddress)
        for (std::size_t i=row.BeginAddress; i<p; ++i)
            for (unsigned char rex:{0x48,0x4c})
                if (data[i]==rex && data[i+1]==0x8d && (data[i+2]&0xc7)==5 && image.literal(i,"meshes\\") &&
                    (!old || data[i+2]==form->prefix)) {
                    ++prefixes;
                    data[i]^=4;
                    const bool accepted=bool(image.find());
                    data[i]^=4;
                    if (accepted) return 8;
                }
    if (prefixes!=(clang?2u:1u)) return 14;
    std::printf("%u changed copies refused\n",refused+prefixes);
    const auto unmodified=image;
    image.constants={};
    if (image.find()) return 9;
    image=unmodified;
    for (const auto& row:image.functions)
        if (p>=row.BeginAddress && p<row.EndAddress) {
            auto duplicate=rows;
            duplicate.push_back(row);
            image.functions=duplicate;
            if (image.find()) return 10;
            image=unmodified;
            // Relocated local slots and unchanged data flow still match.
            if (clang) for (auto local:{p+3,p+20,p+50,last-6}) data[local]+=8;
            else if (old) for (auto local:{p+7,site.afterDtor[0]-image.base-6}) data[local]+=8;
            else { data[p+7]+=8; data[p+83]+=8; }
            return image.find() ? 0 : 11;
        }
    return 12;
}
const unsigned char* image_relative(const unsigned char* next) {
    std::int32_t distance{};
    std::memcpy(&distance,next-4,4);
    return next+distance;
}
// The stream constructor and the path resolver of the game, as RVAs.
int game(const wchar_t* path, std::size_t open, std::size_t target) {
    auto file=load(path);
    if (file.error) return file.error;
    auto& data=file.data;
    if (open+0x120>data.size() || target>=data.size()) return 5;
    auto* code=data.data()+open;
    const auto accepts=[&](std::size_t to){ return callsResolver(code,reinterpret_cast<std::uintptr_t>(data.data()+to)); };
    if (!accepts(target)) return 6;
    if (accepts(target+1)) return 7;
    std::size_t call{};
    for (std::size_t i=0; i+5<0x103; ++i)
        if (code[i]==0xe8 && image_relative(code+i+5)==data.data()+target) call=i;
    const std::vector<unsigned char> original(code,code+0x120);
    const auto refuses=[&](std::size_t at, std::initializer_list<unsigned char> bytes) {
        std::copy(bytes.begin(),bytes.end(),code+at);
        const bool accepted=accepts(target);
        std::copy(original.begin(),original.end(),code);
        return !accepted;
    };
    // Another plugin replaced the entry: a near, an indirect and a pushed jump.
    if (!refuses(0,{0xe9,0,1,0,0}) || !refuses(0,{0xff,0x25,0,0,0,0}) || !refuses(0,{0x68,0,1,0,0,0xc3})) return 8;
    // The call is gone, but its bytes remain inside the operand of a move.
    if (!refuses(call-2,{0x48,0xb8})) return 9;
    // Other arguments, or another reading of the result.
    if (!refuses(call-12,{0xcf}) || !refuses(call-4,{0x18}) || !refuses(call+10,{0xc9}) || !refuses(call+11,{0x74})) return 10;
    return 0;
}
int wmain(int argc, wchar_t** argv) {
    // MSVC build (RDF 1.5.8), modified plugin, Clang build (RDF 1.6.0), the
    // game with the RVAs of Address Library IDs 71014 and 69839, game 1.5.97
    // with those of 69636 and 68484, then any number of earlier MSVC builds
    // (RDF 1.5.1 and 1.5.6).
    if (argc<10) return 20;
    if (auto e=check(argv[1],Build::msvc)) return e;
    if (auto e=check(argv[2],Build::none)) return 20+e;
    if (auto e=check(argv[3],Build::clang)) return 40+e;
    if (auto e=game(argv[4],std::wcstoul(argv[5],nullptr,16),std::wcstoul(argv[6],nullptr,16))) return 60+e;
    if (auto e=game(argv[7],std::wcstoul(argv[8],nullptr,16),std::wcstoul(argv[9],nullptr,16))) return 80+e;
    for (int i=10;i<argc;++i) if (auto e=check(argv[i],Build::older)) return 100+e;
    std::puts("PASS all stock builds, relocated local, modified plugin, ambiguous and unsafe expressions, game constructor");
}
